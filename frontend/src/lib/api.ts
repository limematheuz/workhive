import { requiresAuthenticatedSession } from "./auth-routes.ts";
import { clearSessionCache, getCsrfToken, getSessionReadContext, setCsrfToken } from "./auth.ts";
import { createInflightRequestDeduper } from "./inflight-request.ts";

let activeMutationsCount = 0;
const dedupeRead = createInflightRequestDeduper();

export function hasActiveMutations(): boolean {
    return activeMutationsCount > 0;
}

const CSRF_EXEMPT_PATHS = new Set([
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/forgot-password",
    "/api/v1/auth/reset-password",
    "/api/v1/platform-setup",
    "/api/v1/platform-setup/verify-link",
    "/api/v1/platform-setup/confirm",
    "/api/v1/auth/confirm-email-change",
    "/api/v1/billing/purchases/checkout",
    "/api/v1/billing/purchases/activate",
    "/api/v1/user-invitations/accept",
    "/api/v1/collaborations/invitations/activation-status",
    "/api/v1/collaborations/invitations/verify-code",
    "/api/v1/collaborations/invitations/decline-external",
    "/api/v1/collaborations/sponsored-invitations/accept",
    "/api/v1/client-portal/invitations/accept",
    "/api/v1/contact/",
    "/api/v1/traffic/page-view",
]);

function getApiBaseUrl(): string {
    return "";
}

function requireCurrentSession(context: string): void {
    if (context !== getSessionReadContext()) {
        throw new DOMException("The session changed before the request could be sent", "AbortError");
    }
}

async function ensureCsrfToken(baseUrl: string, context: string): Promise<string | null> {
    const cachedToken = getCsrfToken();
    if (cachedToken) return cachedToken;

    const response = await fetch(`${baseUrl}/api/v1/auth/csrf`, {
        method: "GET",
        credentials: "include",
        cache: "no-store",
    });
    if (!response.ok) return null;

    const data = await response.json() as { csrf_token?: string };
    requireCurrentSession(context);
    if (!data.csrf_token) return null;
    setCsrfToken(data.csrf_token);
    return data.csrf_token;
}

export async function apiFetch(path: string, options: RequestInit = {}): Promise<Response> {
    const baseUrl = getApiBaseUrl();
    const sessionContext = getSessionReadContext();

    const cleanPath = path.startsWith("/") ? path : `/${path}`;
    const url = `${baseUrl}${cleanPath}`;

    const headers = new Headers(options.headers || {});
    if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
        headers.set("Content-Type", "application/json");
    }
    const method = (options.method || "GET").toUpperCase();
    const isMutation = ["POST", "PUT", "PATCH", "DELETE"].includes(method);
    if (isMutation) activeMutationsCount++;

    try {
        if (isMutation) {
            const csrfToken = CSRF_EXEMPT_PATHS.has(cleanPath)
                ? getCsrfToken()
                : await ensureCsrfToken(baseUrl, sessionContext);
            if (csrfToken && !headers.has("X-CSRF-Token")) {
                headers.set("X-CSRF-Token", csrfToken);
            }
        }

        const execute = () => {
            requireCurrentSession(sessionContext);
            return fetch(url, { ...options, headers, credentials: "include" });
        };
        const headerKey = Array.from(headers.entries())
            .sort(([left], [right]) => left.localeCompare(right))
            .map(([name, value]) => `${name}:${value}`)
            .join("|");
        let response = method === "GET"
            ? (await dedupeRead(`${sessionContext}:${method}:${url}:${headerKey}`, execute)).clone()
            : await execute();

        if (isMutation && response.status === 403) {
            const clonedResponse = response.clone();
            const errorData = await clonedResponse.json().catch(() => ({})) as { detail?: string };
            if (errorData.detail === "Invalid or missing CSRF token") {
                requireCurrentSession(sessionContext);
                setCsrfToken("");
                const freshToken = await ensureCsrfToken(baseUrl, sessionContext);
                if (freshToken) {
                    headers.set("X-CSRF-Token", freshToken);
                    response = await execute();
                }
            }
        }

        if (response.status === 401 && sessionContext === getSessionReadContext()) {
            clearSessionCache();
            if (typeof window !== "undefined" && requiresAuthenticatedSession(window.location.pathname)) {
                window.location.replace("/login?next=" + encodeURIComponent(window.location.pathname + (window.location.search || "")));
            }
        }

        return response;
    } finally {
        if (isMutation) {
            activeMutationsCount = Math.max(0, activeMutationsCount - 1);
        }
    }
}

export function resolveApiMediaUrl(url?: string | null): string | null {
    if (!url) return null;
    if (url.startsWith("blob:") || url.startsWith("data:")) return url;

    const baseUrl = getApiBaseUrl();
    if (url.startsWith("/api/") || url.startsWith("/uploads")) {
        return `${baseUrl}${url}`;
    }

    try {
        const parsedUrl = new URL(url)
        if (parsedUrl.pathname.startsWith("/api/") || parsedUrl.pathname.startsWith("/uploads")) {
            return `${baseUrl}${parsedUrl.pathname}${parsedUrl.search}`;
        }
    } catch {
        return url;
    }

    return url;
}

type ParsedApiError = {
    message: string;
    code?: string;
};

export class ApiResponseError extends Error {
    readonly status: number;
    readonly code?: string;

    constructor(message: string, status: number, code?: string) {
        super(message);
        this.name = "ApiResponseError";
        this.status = status;
        this.code = code;
    }
}

async function parseApiError(response: Response, defaultMessage: string): Promise<ParsedApiError> {
    const responseForText = response.clone();
    try {
        const error: unknown = await response.json();
        if (!error || typeof error !== "object") {
            return { message: defaultMessage };
        }
        const errorRecord = error as Record<string, unknown>;
        if (errorRecord.detail) {
            if (typeof errorRecord.detail === "string") {
                return { message: errorRecord.detail };
            }
            if (Array.isArray(errorRecord.detail)) {
                return {
                    message: errorRecord.detail.map((entry: unknown) => {
                        if (entry && typeof entry === "object") {
                            const issue = entry as Record<string, unknown>;
                            if (typeof issue.msg === "string") {
                                const location = Array.isArray(issue.loc)
                                    ? issue.loc.at(-1)
                                    : null;
                                return location ? `${String(location)}: ${issue.msg}` : issue.msg;
                            }
                            return JSON.stringify(issue);
                        }
                        return String(entry);
                    }).join(", "),
                };
            }
            if (typeof errorRecord.detail === "object") {
                const detail = errorRecord.detail as Record<string, unknown>;
                return {
                    message: typeof detail.message === "string"
                        ? detail.message
                        : defaultMessage,
                    code: typeof detail.code === "string" ? detail.code : undefined,
                };
            }
        }
        return {
            message: typeof errorRecord.message === "string"
                ? errorRecord.message
                : defaultMessage,
            code: typeof errorRecord.code === "string" ? errorRecord.code : undefined,
        };
    } catch {
        const text = await responseForText.text().catch(() => "");
        return { message: text.trim() || defaultMessage };
    }
}

export async function extractErrorMessage(response: Response, defaultMessage: string): Promise<string> {
    return (await parseApiError(response, defaultMessage)).message;
}

export async function assertApiResponseOk(
    response: Response,
    defaultMessage: string,
): Promise<void> {
    if (response.ok) return;
    if (response.status >= 500) {
        throw new ApiResponseError(defaultMessage, response.status);
    }
    const error = await parseApiError(response, defaultMessage);
    throw new ApiResponseError(error.message, response.status, error.code ?? response.headers.get("X-WorkHive-Error-Code") ?? undefined);
}
