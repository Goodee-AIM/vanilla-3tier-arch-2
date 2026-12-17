// Keycloak 설정값과 토큰 해석 (브라우저 없이 테스트 가능한 부분)
import { KEYCLOAK } from "../admin/keycloakConfig.js";

// VITE_KEYCLOAK_URL 이 있으면 keycloakConfig.js 값보다 우선
export function keycloakSettings(env = {}, base = KEYCLOAK) {
  const url = (env.VITE_KEYCLOAK_URL || base.url || "").trim().replace(/\/+$/, "");
  if (!url) return null;
  return {
    url,
    realm: env.VITE_KEYCLOAK_REALM || base.realm,
    clientId: env.VITE_KEYCLOAK_CLIENT_ID || base.frontendClientId,
  };
}

export function sessionFromToken(token) {
  if (!token) return null;
  return {
    username: token.preferred_username || token.email || token.sub || "",
    roles: token.realm_access?.roles || [],
  };
}

export function roleLabelKey(roles = []) {
  if (roles.includes("aim-admin")) return "header.roleAdmin";
  if (roles.includes("aim-user")) return "header.roleUser";
  return "header.rolePending";
}
