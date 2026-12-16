// 관리자 화면의 사용자 상태 판정 (Keycloak 사용자 + realm 역할 기준).
// 차단(enabled=false) > 승인(aim-viewer 또는 aim-admin 보유) > 승인 대기
export const VIEWER_ROLE = "aim-viewer";
export const ADMIN_ROLE = "aim-admin";
export const USER_TABS = ["pending", "approved", "disabled"];

export function userStatus(user) {
  if (!user.enabled) return "disabled";
  const roles = user.roles || [];
  if (roles.includes(VIEWER_ROLE) || roles.includes(ADMIN_ROLE)) return "approved";
  return "pending";
}

export function countByStatus(users) {
  const counts = { pending: 0, approved: 0, disabled: 0 };
  for (const user of users) counts[userStatus(user)] += 1;
  return counts;
}

export function displayName(user) {
  return `${user.lastName || ""}${user.firstName || ""}`.trim();
}

export function filterUsers(users, tab, query = "") {
  const q = query.trim().toLowerCase();
  return users
    .filter((user) => userStatus(user) === tab)
    .filter((user) => !q || [user.username, user.email, displayName(user)]
      .join(" ").toLowerCase().includes(q))
    .sort((a, b) => b.createdTimestamp - a.createdTimestamp);
}

// 상태별로 누를 수 있는 작업. 관리자 계정은 화면에서 회수·차단하지 않습니다.
export function availableActions(user) {
  const status = userStatus(user);
  if (status === "pending") return ["approve", "reject"];
  if (status === "approved") return (user.roles || []).includes(ADMIN_ROLE) ? [] : ["revoke", "reject"];
  return ["enable"];
}
