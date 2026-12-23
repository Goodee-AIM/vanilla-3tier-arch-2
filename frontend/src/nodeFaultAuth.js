// Shares the same Keycloak client/session implementation used by mlops.html.
// No mock authorization, no anonymous request fallback, no token storage in HTML.
import { canLogin, getSession, getAccessToken, initAuth, login, isMockMode, isAuthUnavailable } from "./auth/session.js";

const apiPaths = new Set([
  "/node/api/infra/state",
  "/node/api/infra/vms",
  "/node/api/infra/fault/inject",
  "/node/api/infra/fault/recover",
]);
const allowed = () => {
  if (isMockMode()) return false;
  const roles = getSession()?.roles || [];
  return roles.includes("aim-admin") && roles.includes("infra-operator")
    && !roles.includes("aim-pending") && !roles.includes("aim-user");
};
let initComplete = false;
let failed = false;
const notify = () => window.dispatchEvent(new Event("cnc-node-auth-ready"));

window.cncNodeAuth = {
  get authorized() { return initComplete && !failed && allowed(); },
  get canSignIn() { return initComplete && !getSession() && !isMockMode() && !isAuthUnavailable() && canLogin(); },
  get message() {
    if (!initComplete) return "인증 연결 중";
    if (isMockMode() || failed || isAuthUnavailable()) return "Keycloak 인증 연결 실패";
    if (!getSession()) return "로그인 필요";
    if (!allowed()) return "관제 운영자 권한 필요";
    return "";
  },
  signIn: () => login("/node"),
  async request(path, options = {}) {
    const url = new URL(path, window.location.origin);
    if (url.origin !== window.location.origin || url.search || url.hash || !apiPaths.has(url.pathname))
      throw new Error("허용되지 않은 관제 API 경로");
    if (!this.authorized) throw new Error(this.message || "관제 권한 없음");
    const token = await getAccessToken();
    notify();
    if (!token || !this.authorized) throw new Error(this.message || "인증 세션 만료");
    const headers = new Headers(options.headers);
    headers.set("Authorization", "Bearer " + token);
    return fetch(url.pathname, {
      ...options, headers, credentials: "same-origin", cache: "no-store", redirect: "error",
      signal: AbortSignal.timeout(options.method === "POST" ? 15000 : 12000),
    });
  },
};

try {
  await initAuth();
} catch {
  failed = true;
} finally {
  initComplete = true;
  notify();
}
