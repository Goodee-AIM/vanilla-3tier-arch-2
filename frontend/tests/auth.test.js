import assert from "node:assert/strict";
import { test } from "node:test";
import { keycloakSettings, roleLabelKey, sessionFromToken } from "../src/auth/authConfig.js";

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
