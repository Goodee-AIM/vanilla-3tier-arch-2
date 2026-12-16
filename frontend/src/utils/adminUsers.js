// 관리자 화면 사용자 상태 판정
export const USER_ROLE = "aim-user";
export const ADMIN_ROLE = "aim-admin";
export const PENDING_ROLE = "aim-pending";
export const PENDING_GROUP = "pending-members";
export const ASSIGNABLE_ROLES = [USER_ROLE, ADMIN_ROLE];
export const USER_TABS = ["pending", "approved", "disabled"];

export function approvedRoles(user) {
  return (user.roles || []).filter((role) => ASSIGNABLE_ROLES.includes(role));
}

export function hasPendingRole(user) {
  return (user.roles || []).includes(PENDING_ROLE);
}

export function isInPendingGroup(user) {
  return (user.groups || []).includes(PENDING_GROUP);
}

export function userStatus(user) {
  if (!user.enabled) return "disabled";
  if (approvedRoles(user).length > 0) return "approved";
  return "pending";
}

export function isUnassigned(user) {
  return userStatus(user) === "pending" && !isInPendingGroup(user) && !hasPendingRole(user);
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

// 관리자 계정은 회수·차단 대상에서 제외
export function availableActions(user) {
  const status = userStatus(user);
  if (status === "pending") return ["approve", "reject"];
  if (status === "approved") return (user.roles || []).includes(ADMIN_ROLE) ? [] : ["revoke", "reject"];
  return ["enable"];
}
