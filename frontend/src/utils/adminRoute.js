// /admin 경로 판정
export const ADMIN_MENUS = ["users", "mail", "logs"];
export const ENABLED_ADMIN_MENUS = ["users"];

function normalize(pathname) {
  return (pathname || "/").replace(/\/+$/, "") || "/";
}

export function isAdminRoute(pathname) {
  const path = normalize(pathname);
  return path === "/admin" || path.startsWith("/admin/");
}

export function adminMenuFromPath(pathname) {
  const menu = normalize(pathname).split("/")[2];
  return ENABLED_ADMIN_MENUS.includes(menu) ? menu : "users";
}
