// 관리자 화면 목업 데이터 (Keycloak Admin REST API 응답 형식)
const DAY = 86400000;
const now = Date.now();

const users = [
  { id: "u-001", username: "kim.dev", firstName: "민준", lastName: "김", email: "kim.dev@example.com", emailVerified: true, enabled: true, createdTimestamp: now - 0.2 * DAY },
  { id: "u-002", username: "lee.ext", firstName: "서연", lastName: "이", email: "lee.ext@example.com", emailVerified: true, enabled: true, createdTimestamp: now - 1.1 * DAY },
  { id: "u-003", username: "park.qa", firstName: "도윤", lastName: "박", email: "park.qa@example.com", emailVerified: false, enabled: true, createdTimestamp: now - 2.5 * DAY },
  { id: "u-004", username: "choi.pm", firstName: "지우", lastName: "최", email: "choi.pm@example.com", emailVerified: true, enabled: true, createdTimestamp: now - 6 * DAY },
  { id: "u-005", username: "jung.ops", firstName: "하은", lastName: "정", email: "jung.ops@example.com", emailVerified: true, enabled: true, createdTimestamp: now - 9 * DAY },
  { id: "u-006", username: "spam1234", firstName: "", lastName: "", email: "spam1234@example.com", emailVerified: false, enabled: false, createdTimestamp: now - 4 * DAY },
  { id: "u-007", username: "admin.demo", firstName: "관리자", lastName: "", email: "admin@example.com", emailVerified: true, enabled: true, createdTimestamp: now - 20 * DAY },
  { id: "u-008", username: "test.local", firstName: "테스트", lastName: "", email: "test@example.com", emailVerified: true, enabled: true, createdTimestamp: now - 15 * DAY },
];
const roles = {
  "u-001": ["aim-pending"],
  "u-002": ["aim-pending"],
  "u-003": ["aim-pending"],
  "u-006": ["aim-pending"],
  "u-004": ["aim-user"],
  "u-005": ["aim-user"],
  "u-007": ["aim-admin"],
};
const groups = {
  "u-001": ["pending-members"],
  "u-002": ["pending-members"],
  "u-003": ["pending-members"],
  "u-006": ["pending-members"],
};

const reply = (value) => new Promise((resolve) => setTimeout(() => resolve(structuredClone(value)), 150));
const find = (id) => {
  const user = users.find((item) => item.id === id);
  if (!user) throw new Error(`user not found: ${id}`);
  return user;
};
const add = (map, id, value) => { find(id); map[id] = [...new Set([...(map[id] || []), value])]; return reply(null); };
const remove = (map, id, value) => { find(id); map[id] = (map[id] || []).filter((item) => item !== value); return reply(null); };

export const adminApiMock = {
  whoami: () => reply({ username: "admin.demo", roles: ["aim-admin"] }),
  listUsers: () => reply(users),
  getRealmRoles: (id) => reply((roles[id] || []).map((name) => ({ name }))),
  addRealmRole: (id, role) => add(roles, id, role),
  removeRealmRole: (id, role) => remove(roles, id, role),
  getUserGroups: (id) => reply((groups[id] || []).map((name) => ({ name, path: `/${name}` }))),
  addToGroup: (id, group) => add(groups, id, group),
  removeFromGroup: (id, group) => remove(groups, id, group),
  setEnabled: (id, enabled) => {
    find(id).enabled = enabled;
    return reply(null);
  },
};
