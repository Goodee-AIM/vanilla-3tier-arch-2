// 로그인 사용자. Keycloak 연동 전에는 개발 서버(npm run dev)에서만 관리자 목업 사용
const MOCK_SESSION = { username: "admin.demo", roles: ["aim-admin"] };

export function getSession() {
  return import.meta.env?.DEV ? MOCK_SESSION : null;
}

export function hasRole(role) {
  return getSession()?.roles.includes(role) ?? false;
}
