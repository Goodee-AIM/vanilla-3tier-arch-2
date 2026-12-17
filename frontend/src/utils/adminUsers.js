// 관리자 화면: 가입 승인 대기 목록
export const USER_ROLE = "aim-user";
export const ADMIN_ROLE = "aim-admin";
export const ASSIGNABLE_ROLES = [USER_ROLE, ADMIN_ROLE];

// GET /api/admin/users/pending 응답을 목록으로 ([...] 또는 { users: [...] })
export function pendingList(data) {
  const list = Array.isArray(data) ? data : data?.users || data?.items || [];
  return list.map((user) => ({
    id: user.id,
    username: user.username || "",
    email: user.email || "",
    firstName: user.firstName || "",
    lastName: user.lastName || "",
    emailVerified: user.emailVerified !== false,
    createdTimestamp: user.createdTimestamp || 0,
  }));
}

export function displayName(user) {
  return `${user.lastName || ""}${user.firstName || ""}`.trim();
}

export function filterUsers(users, query = "") {
  const q = query.trim().toLowerCase();
  return users
    .filter((user) => !q || [user.username, user.email, displayName(user)]
      .join(" ").toLowerCase().includes(q))
    .sort((a, b) => b.createdTimestamp - a.createdTimestamp);
}
