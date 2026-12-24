// /admin 경로 판정
export const ADMIN_MENUS = ["users", "members", "audit"]; // [변경] 모니터링(Grafana)은 관제 페이지 /monitor.html로 이동

function normalize(pathname) {
  return (pathname || "/").replace(/\/+$/, "") || "/";
}

export function isAdminRoute(pathname) {
  const path = normalize(pathname);
  return path === "/admin" || path.startsWith("/admin/");
}

export function adminMenuFromPath(pathname) {
  const menu = normalize(pathname).split("/")[2];
  return ADMIN_MENUS.includes(menu) ? menu : "users";
}
