"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { PasswordCreationFields } from "@/components/auth/PasswordCreationFields";
import { validatePlatformSetupPassword } from "@/lib/platform-setup-password";
import { confirmPlatformSetup, loadPlatformSetup, type PlatformSetupIdentity } from "@/services/platform-setup.service";

export function PlatformSetupConfirmationForm({ token, identity, onClosed }: {
    token: string; identity: PlatformSetupIdentity; onClosed: () => void;
}) {
    const router = useRouter();
    const [password, setPassword] = useState("");
    const [confirmation, setConfirmation] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (busy) return;
        const validation = validatePlatformSetupPassword(password, confirmation);
        if (validation) { setError(validation); return; }
        setBusy(true);
        setError("");
        try {
            await confirmPlatformSetup(token, password);
            setPassword("");
            setConfirmation("");
            router.replace("/login?next=%2Fdashboard%2Fequipo-plataforma");
        } catch (reason) {
            const current = await loadPlatformSetup().catch(() => null);
            if (current?.available === false) onClosed();
            setError(reason instanceof Error ? reason.message : "No se pudo completar el alta.");
        } finally {
            setBusy(false);
        }
    }

    return <form onSubmit={submit} className="space-y-4">
        <p>Correo confirmado para <strong className="break-all">{identity.email}</strong>. Crea la contraseña de {identity.full_name}.</p>
        <fieldset disabled={busy} className="space-y-4">
            <PasswordCreationFields locale="es" password={password} confirmPassword={confirmation}
                onPasswordChange={setPassword} onConfirmPasswordChange={setConfirmation}
                idPrefix="platform-setup" showLegal={false} minLength={12} />
            <p className="text-sm text-muted-foreground">El máximo es de 72 bytes. Las contraseñas largas con emojis o caracteres acentuados pueden alcanzar antes ese límite.</p>
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            <Button type="submit" className="w-full">{busy ? "Creando cuenta…" : "Crear primer superadmin"}</Button>
        </fieldset>
    </form>;
}
