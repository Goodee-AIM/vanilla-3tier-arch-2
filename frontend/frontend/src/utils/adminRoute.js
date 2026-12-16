// /admin 경로 판정
export function isAdminRoute(pathname) {
  const normalizedPath = (pathname || "/").replace(/\/+$/, "") || "/";
  return normalizedPath === "/admin" || normalizedPath.startsWith("/admin/");
}
