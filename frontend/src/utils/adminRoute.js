// /admin 경로만 관리자 화면으로 보냅니다. 다른 경로는 기존 entryRoute 규칙을 그대로 따릅니다.
export function isAdminRoute(pathname) {
  const normalizedPath = (pathname || "/").replace(/\/+$/, "") || "/";
  return normalizedPath === "/admin" || normalizedPath.startsWith("/admin/");
}
