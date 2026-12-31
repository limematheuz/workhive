"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getAuthFormMessages, preparePasswordResetEmail } from "@/lib/auth-forms";
import { requestPlatformSetup, loadPlatformSetup } from "@/services/platform-setup.service";

export function PlatformSetupForm({ onClosed }: { onClosed: () => void }) {
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [sentTo, setSentTo] = useState("");

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (busy) return;
        const form = event.currentTarget;
        const data = new FormData(form);
        const prepared = preparePasswordResetEmail(String(data.get("email")), getAuthFormMessages("es"));
        const name = String(data.get("full_name")).trim();
        if (prepared.error || !name) {
            setError(prepared.error ?? "Introduce tu nombre completo.");
            return;
        }
        setBusy(true);
        setError("");
        try {
            await requestPlatformSetup({ email: prepared.email, full_name: name, setup_token: String(data.get("setup_token")) });
            form.reset();
            setSentTo(prepared.email);
        } catch (reason) {
            const current = await loadPlatformSetup().catch(() => null);
            if (current?.available === false) onClosed();
            setError(reason instanceof Error ? reason.message : "No se pudo enviar la confirmación.");
        } finally {
            setBusy(false);
        }
    }

    if (sentTo) return <div className="space-y-4" role="status">
        <p>Hemos enviado un enlace a <strong className="break-all">{sentTo}</strong>.</p>
        <p>Ábrelo durante los próximos 10 minutos para confirmar tu correo y elegir la contraseña. Revisa también la carpeta de spam.</p>
        <Button type="button" variant="outline" onClick={() => setSentTo("")}>Volver al formulario</Button>
    </div>;

    return <form onSubmit={submit} className="space-y-4">
        <fieldset disabled={busy} className="space-y-4">
            <div className="space-y-2">
                <Label htmlFor="setup-token">Clave privada de inicialización</Label>
                <Input id="setup-token" name="setup_token" type="password" autoComplete="off" required maxLength={256} />
            </div>
            <div className="space-y-2">
                <Label htmlFor="setup-name">Nombre completo</Label>
                <Input id="setup-name" name="full_name" autoComplete="name" maxLength={100} required />
            </div>
            <div className="space-y-2">
                <Label htmlFor="setup-email">Correo electrónico</Label>
                <Input id="setup-email" name="email" type="email" autoComplete="email" maxLength={254} required />
            </div>
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            <Button type="submit" className="w-full">{busy ? "Enviando confirmación…" : "Confirmar mi correo"}</Button>
        </fieldset>
    </form>;
}
