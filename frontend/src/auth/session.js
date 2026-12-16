// 로그인 사용자. Keycloak 연동 전에는 개발 서버(npm run dev)에서만 목업 사용
const MOCK_SESSION = { username: "admin.demo", roles: ["aim-admin"] };
const MOCK_LOGOUT_KEY = "aim-mock-logged-out";

const isDev = () => Boolean(import.meta.env?.DEV);

export function getSession() {
  if (!isDev() || sessionStorage.getItem(MOCK_LOGOUT_KEY) === "1") return null;
  return MOCK_SESSION;
}

export function hasRole(role) {
  return getSession()?.roles.includes(role) ?? false;
}

// Keycloak 연동 전에는 개발 서버에서만 로그인 버튼 표시
export function canLogin() {
  return isDev();
}

export function login() {
  sessionStorage.removeItem(MOCK_LOGOUT_KEY);
  window.location.reload();
}

export function logout() {
  sessionStorage.setItem(MOCK_LOGOUT_KEY, "1");
  window.location.reload();
}
