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

// [변경] 로그인 후 돌아올 주소. 버튼 클릭 이벤트 등 문자열이 아닌 값이나 다른 사이트 주소는 무시하고 지금 페이지로
// 이유: onClick={login} 이 이벤트 객체를 넘겨 redirect_uri가 "/[object Object]"가 되던 문제
export function loginRedirectUri(target, currentHref, origin) {
  if (typeof target !== "string" || !target) return currentHref;
  try {
    const url = new URL(target, origin);
    return url.origin === origin ? url.href : currentHref;
  } catch {
    return currentHref;
  }
}

// [추가] 승인 상태. 백엔드 /api/auth/me와 같은 기준: aim-pending이 있거나 승인 역할이 없으면 대기
export function isPendingRoles(roles = []) {
  if (roles.includes("aim-pending")) return true;
  return !roles.includes("aim-user") && !roles.includes("aim-admin");
}

// [추가] 대시보드·관리자 화면은 로그인 필수. 화면을 그리기 전에 무엇을 할지 결정
// Keycloak 주소가 없으면(canLogin=false) 예전처럼 그대로 표시
export function entryAction({ protectedPage, hasSession, canLogin, authUnavailable }) {
  if (!protectedPage || hasSession || !canLogin) return "render";
  return authUnavailable ? "unavailable" : "login";
}

// [추가] 회원 탈퇴 메뉴 표시 여부. 승인된 일반 사용자(aim-user)만. 관리자(aim-admin)와 승인 대기는 숨김
// Keycloak도 aim-user에 붙은 delete-account 권한이 있어야 탈퇴를 허용함 (화면은 안내용, 실제 검사는 Keycloak)
export function canDeleteAccount(roles = []) {
  return roles.includes("aim-user") && !roles.includes("aim-admin") && !isPendingRoles(roles);
}
