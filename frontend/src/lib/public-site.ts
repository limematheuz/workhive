import { isDedicatedApplicationPath } from "./auth-routes.ts";
import type { Metadata } from "next";

export const PUBLIC_SITE_METADATA: Metadata = {
    title: "WorkHive | Gestión para empresas de servicios",
    description:
        "Planifica trabajos, coordina equipos, registra horas y gestiona presupuestos y facturación con WorkHive.",
    alternates: { canonical: "https://workhive.es" },
    openGraph: {
        title: "WorkHive | Gestión para empresas de servicios",
        description: "Operaciones, equipos y facturación conectados en una única plataforma.",
        url: "https://workhive.es",
        siteName: "WorkHive",
        type: "website",
    },
};

function normalizeHostname(value: string | null | undefined): string {
    return (value ?? "")
        .trim()
        .toLowerCase()
        .replace(/:\d+$/, "")
        .replace(/\.$/, "");
}

export function getCanonicalAppHost(
    appDomain = process.env.APP_DOMAIN,
    marketingDomain = process.env.MARKETING_DOMAIN ?? "localhost",
): string {
    const configuredAppHost = normalizeHostname(appDomain);
    if (configuredAppHost) return configuredAppHost;

    const configuredMarketingHost = normalizeHostname(marketingDomain);
    return configuredMarketingHost ? `app.${configuredMarketingHost}` : "";
}

const APP_ONLY_PATHS = new Set([
    "/platform-setup",
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
    "/accept-invitation",
    "/confirm-email-change",
    "/plataforma",
]);

export function isAppOnlyPath(pathname: string): boolean {
    return isDedicatedApplicationPath(pathname) || APP_ONLY_PATHS.has(pathname)
        || pathname === "/dashboard"
        || pathname.startsWith("/dashboard/")
        || pathname === "/subscription"
        || pathname.startsWith("/subscription/");
}

export function shouldRedirectPublicAppRoute(
    hostHeader: string | null,
    pathname: string,
    environment = process.env.NODE_ENV,
    marketingDomain = process.env.MARKETING_DOMAIN ?? "localhost",
): boolean {
    if (environment === "development") return false;
    return isPublicSiteHost(hostHeader, marketingDomain) && isAppOnlyPath(pathname);
}

export function isPublicSiteHost(
    hostHeader: string | null,
    marketingDomain = process.env.MARKETING_DOMAIN ?? "localhost",
): boolean {
    const hostname = normalizeHostname(hostHeader);
    const domain = normalizeHostname(marketingDomain);

    return Boolean(domain) && (hostname === domain || hostname === `www.${domain}`);
}
