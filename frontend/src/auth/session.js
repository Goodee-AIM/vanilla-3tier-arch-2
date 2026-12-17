// 로그인 사용자. Keycloak 주소가 있으면 Keycloak, 없으면 개발 서버에서만 목업
import Keycloak from "keycloak-js";
import { keycloakSettings, sessionFromToken } from "./authConfig.js";

const MOCK_SESSION = { username: "admin.demo", roles: ["aim-admin"] };
const MOCK_LOGOUT_KEY = "aim-mock-logged-out";
const INIT_TIMEOUT_MS = 5000;

const env = import.meta.env || {};
const settings = keycloakSettings(env);
let keycloak = null;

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
export function login(target = window.location.href) {
  if (keycloak) return keycloak.login({ redirectUri: new URL(target, window.location.origin).href });
  sessionStorage.removeItem(MOCK_LOGOUT_KEY);
  window.location.reload();
}

export function logout() {
  if (keycloak) return keycloak.logout({ redirectUri: `${window.location.origin}/` });
  sessionStorage.setItem(MOCK_LOGOUT_KEY, "1");
  window.location.reload();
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
