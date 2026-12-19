// 로그인 사용자. Keycloak 주소가 있으면 Keycloak, 없으면 개발 서버에서만 목업
import Keycloak from "keycloak-js";
import { isPendingRoles, keycloakSettings, loginRedirectUri, sessionFromToken } from "./authConfig.js"; // [변경] isPendingRoles 추가

const MOCK_SESSION = { username: "admin.demo", roles: ["aim-admin"] };
const MOCK_LOGOUT_KEY = "aim-mock-logged-out";
const INIT_TIMEOUT_MS = 5000;

const env = import.meta.env || {};
const settings = keycloakSettings(env);
let keycloak = null;
let authFailed = false; // [추가] Keycloak 연결 실패 여부 (로그인 필수 화면에서 안내용)

// 화면을 그리기 전에 한 번 호출. 실패해도 비로그인 상태로 계속 진행
export async function initAuth() {
  if (!settings) return;
  const kc = new Keycloak(settings);
  kc.onTokenExpired = () => kc.updateToken(30).catch(() => kc.clearToken());
  try {
    await Promise.race([
      kc.init({
        onLoad: "check-sso",
        pkceMethod: "S256",
        responseMode: "query",
        checkLoginIframe: false,
        messageReceiveTimeout: INIT_TIMEOUT_MS,
        silentCheckSsoRedirectUri: `${window.location.origin}/silent-check-sso.html`,
      }),
      new Promise((_, reject) => setTimeout(() => reject(new Error("keycloak init timeout")), INIT_TIMEOUT_MS)),
    ]);
  } catch (error) {
    authFailed = true; // [추가]
    console.warn("Keycloak 연결 실패, 비로그인으로 표시", error);
  }
  keycloak = kc;
}

// Keycloak 주소가 없는 개발 서버(npm run dev)면 목업
export const isMockMode = () => !settings && Boolean(env.DEV);

export function getSession() {
  if (keycloak) return keycloak.authenticated ? sessionFromToken(keycloak.tokenParsed) : null;
  if (!isMockMode() || sessionStorage.getItem(MOCK_LOGOUT_KEY) === "1") return null;
  return MOCK_SESSION;
}

export function hasRole(role) {
  return getSession()?.roles.includes(role) ?? false;
}

export function canLogin() {
  return Boolean(keycloak) || isMockMode();
}

// 로그인 후 돌아올 주소. 기본은 지금 페이지
// [변경] target 검사는 loginRedirectUri에서 (이벤트 객체가 넘어와도 안전하게)
export function login(target) {
  const { href, origin } = window.location;
  if (keycloak) return keycloak.login({ redirectUri: loginRedirectUri(target, href, origin) });
  sessionStorage.removeItem(MOCK_LOGOUT_KEY);
  window.location.reload();
}

export function logout() {
  if (keycloak) return keycloak.logout({ redirectUri: `${window.location.origin}/` });
  sessionStorage.setItem(MOCK_LOGOUT_KEY, "1");
  window.location.reload();
}

// [추가] 회원 탈퇴. Keycloak 기본 탈퇴 화면(kc_action=delete_account)으로 이동해 한 번 더 확인받음
// 탈퇴하든 취소하든 처음 화면(/)으로 돌아옴
export function deleteAccount() {
  if (keycloak) return keycloak.login({ action: "delete_account", redirectUri: `${window.location.origin}/` });
  sessionStorage.setItem(MOCK_LOGOUT_KEY, "1"); // 개발 목업: 로그아웃으로 대신
  window.location.href = "/";
}

// API 호출용 토큰. 만료 30초 전이면 먼저 갱신. 비로그인이면 null
export async function getAccessToken() {
  if (!keycloak?.authenticated) return null;
  try {
    await keycloak.updateToken(30);
    return keycloak.token;
  } catch {
    keycloak.clearToken();
    return null;
  }
}

// fetch 대신 사용하면 로그인 상태일 때 Authorization: Bearer 를 붙임
export async function authFetch(input, options = {}) {
  const token = await getAccessToken();
  if (!token) return fetch(input, options);
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return fetch(input, { ...options, headers });
}

// [추가] 로그인했지만 아직 승인 전인 사용자 (승인 대기 화면 표시용)
export function isPendingSession() {
  const session = getSession();
  return Boolean(session) && isPendingRoles(session.roles);
}

// [추가] 토큰을 강제로 새로 받아 최신 역할 확인. 거절(계정 비활성화)·세션 만료·네트워크 오류면 ok:false
export async function refreshSession() {
  if (!keycloak) return { ok: Boolean(getSession()), session: getSession() };
  if (!keycloak.authenticated) return { ok: false, session: null };
  try {
    await keycloak.updateToken(-1);
    return { ok: true, session: sessionFromToken(keycloak.tokenParsed) };
  } catch {
    return { ok: false, session: null };
  }
}

// [추가] Keycloak 주소는 있는데 연결에 실패한 상태
export function isAuthUnavailable() {
  return authFailed;
}
