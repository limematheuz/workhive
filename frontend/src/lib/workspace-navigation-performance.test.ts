import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";

const navigationProvider = readFileSync(
    new URL("../components/dashboard/WorkspaceNavigationProvider.tsx", import.meta.url),
    "utf8",
);
const dashboardLayout = readFileSync(
    new URL("../app/dashboard/layout.tsx", import.meta.url),
    "utf8",
);
const profileHook = readFileSync(
    new URL("../hooks/useProfile.ts", import.meta.url),
    "utf8",
);
const invoicesWorkspace = readFileSync(
    new URL("../components/invoices/use-invoices-workspace.ts", import.meta.url),
    "utf8",
);

function collectTsFiles(dir: string): string[] {
    const entries: string[] = [];
    for (const name of readdirSync(dir)) {
        const full = join(dir, name);
        if (statSync(full).isDirectory()) {
            entries.push(...collectTsFiles(full));
        } else if (/\.(ts|tsx)$/.test(name) && !name.includes(".test.")) {
            entries.push(full);
        }
    }
    return entries;
}

test("WorkspaceNavigationProvider avoids re-fetching access when the user object identity changes", () => {
    assert.match(navigationProvider, /useEffectEvent/);
    assert.match(navigationProvider, /\},\[context,revision\]\)/);
    assert.doesNotMatch(navigationProvider, /\},\[context,revision,user\]\)/);
});

test("DashboardLayout onboarding effect depends on stable primitive identifiers instead of user", () => {
    assert.match(dashboardLayout, /\[canCheckOnboarding,\s*userId,\s*userCompanyId\]/);
    assert.doesNotMatch(dashboardLayout, /\[user,\s*loading,\s*isClientPortal,\s*isPartnerPortal\]/);
});

test("dashboard routes and core workspace hooks do not depend on raw user object in useEffect", () => {
    const dashboardDir = new URL("../app/dashboard/", import.meta.url).pathname;
    const files = [
        ...collectTsFiles(dashboardDir),
        new URL("../hooks/useProfile.ts", import.meta.url).pathname,
        new URL("../components/invoices/use-invoices-workspace.ts", import.meta.url).pathname,
        new URL("../components/companies/TrialRequestsPanel.tsx", import.meta.url).pathname,
    ];
    for (const file of files) {
        const text = readFileSync(file, "utf8");
        const lines = text.split("\n");
        for (let i = 0; i < lines.length; i += 1) {
            if (!lines[i].includes("useEffect(")) continue;
            const block = lines.slice(i, Math.min(lines.length, i + 45)).join("\n");
            const depMatch = block.match(/\}\s*,\s*\[([^\]]*)\]\s*\)/);
            if (!depMatch) continue;
            assert.doesNotMatch(
                depMatch[1],
                /\buser\b(?!\?|\.)/,
                `${file}:${i + 1} has raw 'user' in useEffect dependencies: [${depMatch[1]}]`,
            );
        }
    }
});

test("useProfile routes active-team polling through useBackgroundPolling without raw setInterval", () => {
    assert.match(profileHook, /useBackgroundPolling/);
    assert.doesNotMatch(profileHook, /setInterval\(\s*loadActiveTeam/);
});

test("useInvoicesWorkspace parallelizes completed jobs and clients reads", () => {
    assert.match(
        invoicesWorkspace,
        /Promise\.all\(\[\s*InvoiceService\.getCompletedJobs\(\),\s*ClientService\.getClients\(true\)/,
    );
});
