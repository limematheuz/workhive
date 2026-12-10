import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const navigationProvider = readFileSync(
    new URL("../components/dashboard/WorkspaceNavigationProvider.tsx", import.meta.url),
    "utf8",
);
const dashboardLayout = readFileSync(
    new URL("../app/dashboard/layout.tsx", import.meta.url),
    "utf8",
);

test("WorkspaceNavigationProvider avoids re-fetching access when the user object identity changes", () => {
    assert.match(navigationProvider, /useEffectEvent/);
    assert.match(navigationProvider, /\},\[context,revision\]\)/);
    assert.doesNotMatch(navigationProvider, /\},\[context,revision,user\]\)/);
});

test("DashboardLayout onboarding effect depends on stable primitive identifiers instead of user", () => {
    assert.match(dashboardLayout, /\[canCheckOnboarding,\s*userId,\s*userCompanyId\]/);
    assert.doesNotMatch(dashboardLayout, /\[user,\s*loading,\s*isClientPortal,\s*isPartnerPortal\]/);
});
