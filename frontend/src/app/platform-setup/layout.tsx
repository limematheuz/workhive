import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
    title: "Configuración inicial | WorkHive",
    robots: { index: false, follow: false },
};

export default function PlatformSetupLayout({ children }: { children: ReactNode }) {
    return children;
}
