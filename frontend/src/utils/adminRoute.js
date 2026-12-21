// /admin 경로 판정
export const ADMIN_MENUS = ["users", "members", "audit", "monitoring"]; // [변경] 작업 기록, 모니터링(Grafana), 회원 목록 메뉴 추가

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
