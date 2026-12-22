import { authFetch, canLogin, getSession, initAuth, login } from "./auth/session.js";

await initAuth();
const session = getSession();
window.cncFaultAuth = {
  authorized: Boolean(session?.roles.includes("aim-admin") && !session.roles.includes("aim-pending")),
  canSignIn: !session && canLogin(),
  signIn: () => login(),
  request: (path, options = {}) => authFetch(path, {
    ...options,
    signal: AbortSignal.timeout(options.method === "POST" ? 45000 : 12000),
  }),
};
window.dispatchEvent(new Event("cnc-fault-auth-ready"));
