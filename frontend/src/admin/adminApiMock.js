// 관리자 화면 목업 (개발 서버 전용)
import { pendingList } from "../utils/adminUsers.js";

const DAY = 86400000;
const now = Date.now();

let users = [
  { id: "u-001", username: "kim.dev", firstName: "민준", lastName: "김", email: "kim.dev@example.com", emailVerified: true, createdTimestamp: now - 0.2 * DAY },
  { id: "u-002", username: "lee.ext", firstName: "서연", lastName: "이", email: "lee.ext@example.com", emailVerified: true, createdTimestamp: now - 1.1 * DAY },
  { id: "u-003", username: "park.qa", firstName: "도윤", lastName: "박", email: "park.qa@example.com", emailVerified: false, createdTimestamp: now - 2.5 * DAY },
  { id: "u-006", username: "spam1234", firstName: "", lastName: "", email: "spam1234@example.com", emailVerified: false, createdTimestamp: now - 4 * DAY },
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
};
