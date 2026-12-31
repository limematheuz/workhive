import assert from "node:assert/strict";
import test from "node:test";
import { validatePlatformSetupPassword } from "./platform-setup-password.ts";
import { getPasswordChecks, isStrongPassword } from "./password-strength.ts";

test("platform setup requires 12 characters while existing password policy remains usable", () => {
    const short = "Abcd123!";
    assert.equal(isStrongPassword(short), true);
    assert.equal(isStrongPassword(short, 12), false);
    assert.match(validatePlatformSetupPassword(short, short)!, /12 caracteres/);
    assert.equal(getPasswordChecks(short, "es", 12)[0].label, "Mínimo 12 caracteres");
});

test("platform setup rejects missing categories, mismatches and passwords over 72 UTF-8 bytes", () => {
    for (const password of ["abcdefghijklmnop", "ABCDEFGHIJKLMN", "Abcdefghijklmnop", "Abcdefghijklmn12"]) {
        assert.ok(validatePlatformSetupPassword(password, password));
    }
    assert.match(validatePlatformSetupPassword("Owner@Password2026", "different")!, /coincidir/);
    const unicode = "Owner1!" + "é".repeat(34);
    assert.ok(unicode.length < 72);
    assert.match(validatePlatformSetupPassword(unicode, unicode)!, /72 bytes/);
    assert.equal(validatePlatformSetupPassword("Owner@Password2026", "Owner@Password2026"), null);
});
