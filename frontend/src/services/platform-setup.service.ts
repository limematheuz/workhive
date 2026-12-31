import { apiFetch, assertApiResponseOk } from "@/lib/api";

const path = "/api/v1/platform-setup";

export type PlatformSetupInput = {
    email: string;
    full_name: string;
    setup_token: string;
};

export type PlatformSetupIdentity = { email: string; full_name: string };

export async function loadPlatformSetup(): Promise<{ available: boolean }> {
    const response = await apiFetch(path, { cache: "no-store" });
    await assertApiResponseOk(response, "No se pudo comprobar la inicialización.");
    return response.json();
}

export async function requestPlatformSetup(input: PlatformSetupInput): Promise<void> {
    const response = await apiFetch(path, { method: "POST", body: JSON.stringify(input), cache: "no-store" });
    await assertApiResponseOk(response, "No se pudo enviar el correo de confirmación.");
}

export async function loadSetupVerification(verification_token: string): Promise<PlatformSetupIdentity> {
    const response = await apiFetch(path + "/verify-link", {
        method: "POST", body: JSON.stringify({ verification_token }), cache: "no-store",
    });
    await assertApiResponseOk(response, "El enlace no es válido o ha caducado.");
    return response.json();
}

export async function confirmPlatformSetup(verification_token: string, password: string): Promise<void> {
    const response = await apiFetch(path + "/confirm", {
        method: "POST", body: JSON.stringify({ verification_token, password }), cache: "no-store",
    });
    await assertApiResponseOk(response, "No se pudo crear el primer superadmin.");
}
