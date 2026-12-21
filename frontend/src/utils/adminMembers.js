// [추가] 관리자 화면: 회원 목록(GET /api/admin/users). 보기만
import { displayName } from "./adminUsers.js";

export const MEMBER_FILTERS = ["", "admin", "user", "pending", "rejected"];

export function memberList(data) {
  const list = Array.isArray(data) ? data : data?.users || [];
  return list.map((user) => ({
    id: user.id,
    username: user.username || "",
    email: user.email || "",
    firstName: user.firstName || "",
    lastName: user.lastName || "",
    role: user.role || "",
    status: user.status || "",
    createdTimestamp: user.createdTimestamp || 0,
  }));
}

// 나눠 보기 기준: 관리자 / 일반 / 대기 / 거절됨
export function memberGroup(user) {
  if (user.status === "pending" || user.status === "rejected") return user.status;
  return user.role === "aim-admin" ? "admin" : "user";
}

export function filterMembers(users, query = "", group = "") {
  const q = query.trim().toLowerCase();
  return users
    .filter((user) => !group || memberGroup(user) === group)
    .filter((user) => !q || [user.username, user.email, displayName(user)].join(" ").toLowerCase().includes(q))
    .sort((a, b) => b.createdTimestamp - a.createdTimestamp);
}
