import { isStrongPassword } from "./password-strength.ts";

export function validatePlatformSetupPassword(password: string, confirmation: string): string | null {
    if (!isStrongPassword(password, 12)) return "Usa al menos 12 caracteres, con mayúsculas, minúsculas, números y símbolos.";
    if (new TextEncoder().encode(password).byteLength > 72) return "La contraseña supera el máximo de 72 bytes.";
    if (password !== confirmation) return "Las contraseñas deben coincidir.";
    return null;
}
