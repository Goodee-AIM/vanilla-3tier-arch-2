/**
 * Keep the existing hash-based dashboard deep links functional.
 * Only the site root is a landing page; /dashboard loads the original App.
 */
export function shouldRenderDashboard(pathname, hash = "") {
  const normalizedPath = (pathname || "/").replace(/\/+$/, "") || "/";
  return normalizedPath !== "/" || hash === "#monitoring" || hash === "#alerts";
}

// /login: 프론트의 로그인 입구. Keycloak 로그인 화면으로 보냄
export function isLoginRoute(pathname) {
  return ((pathname || "/").replace(/\/+$/, "") || "/") === "/login";
}

// 로그인 후 이동할 곳 (?next=/admin). 같은 사이트 경로만 허용
export function loginNext(search = "") {
  const next = new URLSearchParams(search).get("next") || "";
  return next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : "/dashboard";
}
