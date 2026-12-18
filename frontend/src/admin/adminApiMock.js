// 관리자 화면 목업 (개발 서버 전용)
import { pendingList } from "../utils/adminUsers.js";
import { auditList } from "../utils/auditLogs.js"; // [추가] 작업 기록 목업

const DAY = 86400000;
const now = Date.now();

let users = [
  { id: "u-001", username: "kim.dev", firstName: "민준", lastName: "김", email: "kim.dev@example.com", emailVerified: true, createdTimestamp: now - 0.2 * DAY },
  { id: "u-002", username: "lee.ext", firstName: "서연", lastName: "이", email: "lee.ext@example.com", emailVerified: true, createdTimestamp: now - 1.1 * DAY },
  { id: "u-003", username: "park.qa", firstName: "도윤", lastName: "박", email: "park.qa@example.com", emailVerified: false, createdTimestamp: now - 2.5 * DAY },
  { id: "u-006", username: "spam1234", firstName: "", lastName: "", email: "spam1234@example.com", emailVerified: false, createdTimestamp: now - 4 * DAY },
];

// [추가] 작업 기록 목업
const iso = (ms) => new Date(ms).toISOString();
const audit = [
  // [추가] 사용자 활동 목업
  { id: 5, created_at: iso(now - 0.01 * DAY), actor_type: "user", actor_id: "5f0c2a9e-1b7d-4c1e-9a55-2f1e0c6d8b11", action: "measurement.upload", target_id: "1042", result: "success", detail: "http=201", source_ip: "10.10.1.52" },
  { id: 4, created_at: iso(now - 0.02 * DAY), actor_type: "user", action: "alert.acknowledge", target_id: "318", result: "denied", detail: "http=429", source_ip: "10.10.1.52" },
  { id: 3, created_at: iso(now - 0.05 * DAY), actor_type: "admin", actor_name: "admin", action: "user.approve", target_name: "choi.ops", result: "success", detail: "role=aim-user", source_ip: "10.10.1.77", via_vpn: true },
  { id: 2, created_at: iso(now - 0.3 * DAY), actor_type: "admin", actor_name: "admin", action: "user.reject", target_name: "test999", result: "success", source_ip: "10.10.1.77", via_vpn: true },
  { id: 1, created_at: iso(now - 0.4 * DAY), actor_type: "system", action: "user.signup", target_name: "kim.dev", result: "success" },
];

const reply = (value) => new Promise((resolve) => setTimeout(() => resolve(structuredClone(value)), 150));
const removeUser = (id) => {
  if (!users.some((user) => user.id === id)) throw new Error(`user not found: ${id}`);
  users = users.filter((user) => user.id !== id);
  return reply(null);
};

export const adminApiMock = {
  listPending: () => reply(users).then(pendingList),
  approve: (id) => removeUser(id),
  reject: (id) => removeUser(id),
  listAudit: (actorType) => reply(actorType ? audit.filter((row) => row.actor_type === actorType) : audit).then(auditList), // [변경] 나눠 보기
};
