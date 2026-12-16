// 관리자 화면의 사용자 상태 판정 (Keycloak 사용자 + realm 역할 + 그룹 기준).
// - 신규 가입자는 pending-members 그룹 + aim-pending 역할 → 승인 대기
// - 승인 = pending-members에서 제거 + aim-pending 제거 + 관리자가 고른 realm 역할(aim-user 또는 aim-admin) 부여
// 판정 순서: 차단(enabled=false) > 승인(aim-user/aim-admin 보유) > 승인 대기
export const USER_ROLE = "aim-user";
export const ADMIN_ROLE = "aim-admin";
export const PENDING_ROLE = "aim-pending";
export const ASSIGNABLE_ROLES = [USER_ROLE, ADMIN_ROLE];
export const PENDING_GROUP = "pending-members";
export const USER_TABS = ["pending", "approved", "disabled"];

export function approvedRoles(user) {
  return (user.roles || []).filter((role) => ASSIGNABLE_ROLES.includes(role));
}

export function isInPendingGroup(user) {
  return (user.groups || []).includes(PENDING_GROUP);
}

export function userStatus(user) {
  if (!user.enabled) return "disabled";
  if (approvedRoles(user).length > 0) return "approved";
  return "pending";
}

export function hasPendingRole(user) {
  return (user.roles || []).includes(PENDING_ROLE);
}

// 승인 대기 탭에 있지만 pending-members 그룹도 aim-pending 역할도 없는 계정 (관리자가 직접 만든 계정 등) 표시용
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

// 상태별로 누를 수 있는 작업. aim-admin 계정은 화면에서 회수·차단하지 않습니다 (관리자 잠김 방지).
export function availableActions(user) {
  const status = userStatus(user);
  if (status === "pending") return ["approve", "reject"];
  if (status === "approved") return (user.roles || []).includes(ADMIN_ROLE) ? [] : ["revoke", "reject"];
  return ["enable"];
}
