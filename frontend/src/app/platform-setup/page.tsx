"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AuthShell } from "@/components/auth/AuthShell";
import { Button } from "@/components/ui/button";
import { PlatformSetupForm } from "@/features/platform-setup/PlatformSetupForm";
import { PlatformSetupConfirmationForm } from "@/features/platform-setup/PlatformSetupConfirmationForm";
import { loadPlatformSetup, loadSetupVerification, type PlatformSetupIdentity } from "@/services/platform-setup.service";

type SetupView =
    | { kind: "loading" } | { kind: "initial" } | { kind: "closed" }
    | { kind: "confirmation"; token: string; identity: PlatformSetupIdentity }
    | { kind: "error"; message: string };

export default function PlatformSetupPage() {
    const [view, setView] = useState<SetupView>({ kind: "loading" });
    const pendingView = useRef<Promise<SetupView> | null>(null);

    useEffect(() => {
        if (pendingView.current === null) {
            const token = new URLSearchParams(window.location.hash.slice(1)).get("token");
            // Read mailbox proof once, then keep it only in this page's memory.
            if (token) window.history.replaceState(window.history.state, "", window.location.pathname);
            pendingView.current = token
                ? loadSetupVerification(token).then(identity => ({ kind: "confirmation", token, identity }))
                : loadPlatformSetup().then(result => ({ kind: result.available ? "initial" : "closed" }));
        }
        let active = true;
        void pendingView.current.then(result => { if (active) setView(result); }).catch(reason => {
            if (active) setView({ kind: "error", message: reason instanceof Error ? reason.message : "No se pudo comprobar la inicialización." });
        });
        return () => { active = false; };
    }, []);

    async function restart() {
        setView({ kind: "loading" });
        try {
            const status = await loadPlatformSetup();
            setView({ kind: status.available ? "initial" : "closed" });
        } catch {
            setView({ kind: "error", message: "No se pudo comprobar la inicialización." });
        }
    }

    return <AuthShell contentClassName="justify-center py-6">
        <section className="space-y-6 rounded-2xl border bg-card p-6 shadow-sm">
            <h1 className="text-2xl font-semibold">Configuración inicial de WorkHive</h1>
            {view.kind === "loading" && <p role="status">Comprobando disponibilidad…</p>}
            {view.kind === "error" && <div className="space-y-4">
                <p role="alert">{view.message}</p><Button type="button" onClick={restart}>Solicitar un nuevo enlace</Button>
            </div>}
            {view.kind === "initial" && <>
                <p className="text-sm text-muted-foreground">La clave privada del despliegue permite iniciar el alta. Primero verificaremos tu correo y después podrás elegir la contraseña.</p>
                <PlatformSetupForm onClosed={() => setView({ kind: "closed" })} />
            </>}
            {view.kind === "confirmation" && <PlatformSetupConfirmationForm token={view.token} identity={view.identity} onClosed={() => setView({ kind: "closed" })} />}
            {view.kind === "closed" && <>
                <p>La inicialización está cerrada o todavía no está habilitada por el operador.</p>
                <Button asChild><Link href="/login">Ir al inicio de sesión</Link></Button>
            </>}
        </section>
    </AuthShell>;
}
