import assert from "node:assert/strict";
import { test } from "node:test";
import { canDeleteAccount, entryAction, keycloakSettings, loginRedirectUri, roleLabelKey, sessionFromToken } from "../src/auth/authConfig.js";

const base = { url: "", realm: "aim", frontendClientId: "aim-frontend" };

test("no Keycloak url keeps login hidden", () => {
  assert.equal(keycloakSettings({}, base), null);
  assert.equal(keycloakSettings({ VITE_KEYCLOAK_URL: "  " }, base), null);
});

test("Keycloak url from env or config", () => {
  assert.deepEqual(keycloakSettings({ VITE_KEYCLOAK_URL: "https://kc.example.com/auth/" }, base), {
    url: "https://kc.example.com/auth", realm: "aim", clientId: "aim-frontend",
  });
  assert.equal(keycloakSettings({}, { ...base, url: "https://kc.example.com" }).url, "https://kc.example.com");
});

test("session uses realm roles from the token", () => {
  assert.equal(sessionFromToken(undefined), null);
  assert.deepEqual(
    sessionFromToken({ preferred_username: "kim", realm_access: { roles: ["aim-user"] } }),
    { username: "kim", roles: ["aim-user"] },
  );
  assert.deepEqual(sessionFromToken({ sub: "id-1" }), { username: "id-1", roles: [] });
});

test("header role label", () => {
  assert.equal(roleLabelKey(["aim-admin", "aim-user"]), "header.roleAdmin");
  assert.equal(roleLabelKey(["aim-user"]), "header.roleUser");
  assert.equal(roleLabelKey(["aim-pending"]), "header.rolePending");
});

test("login redirect stays on this site and ignores click events", () => {
  const here = "https://aimw.duckdns.org/dashboard";
  const origin = "https://aimw.duckdns.org";
  assert.equal(loginRedirectUri(undefined, here, origin), here);
  assert.equal(loginRedirectUri({ type: "click" }, here, origin), here);
  assert.equal(loginRedirectUri("/admin", here, origin), "https://aimw.duckdns.org/admin");
  assert.equal(loginRedirectUri("https://evil.example/x", here, origin), here);
  assert.equal(loginRedirectUri("//evil.example/x", here, origin), here);
});

test("dashboard and admin need login when Keycloak is set", () => {
  const base = { protectedPage: true, hasSession: false, canLogin: true, authUnavailable: false };
  assert.equal(entryAction(base), "login");
  assert.equal(entryAction({ ...base, hasSession: true }), "render");
  assert.equal(entryAction({ ...base, protectedPage: false }), "render");
  assert.equal(entryAction({ ...base, canLogin: false }), "render");
  assert.equal(entryAction({ ...base, authUnavailable: true }), "unavailable");
});

// [추가] 회원 탈퇴 메뉴는 승인된 일반 사용자에게만
test("delete account menu only for approved users", () => {
  assert.equal(canDeleteAccount(["aim-user"]), true);
  assert.equal(canDeleteAccount(["aim-admin"]), false);
  assert.equal(canDeleteAccount(["aim-admin", "aim-user"]), false);
  assert.equal(canDeleteAccount(["aim-user", "aim-pending"]), false);
  assert.equal(canDeleteAccount(["aim-pending"]), false);
  assert.equal(canDeleteAccount([]), false);
  assert.equal(canDeleteAccount(), false);
});
