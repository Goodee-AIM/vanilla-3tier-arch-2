// 가짜 데이터 계층 (Keycloak 연결 전).
// 함수 이름과 반환 형식을 Keycloak Admin REST API에 맞춰 두었습니다.
// Keycloak 연결 시 같은 함수를 가진 adminApiKeycloak.js를 만들고 adminApi.js의 import만 바꿉니다.
//   listUsers()                GET    /admin/realms/{realm}/users
//   getRealmRoles(id)          GET    /admin/realms/{realm}/users/{id}/role-mappings/realm
//   addRealmRole(id, role)     POST   /admin/realms/{realm}/users/{id}/role-mappings/realm
//   removeRealmRole(id, role)  DELETE /admin/realms/{realm}/users/{id}/role-mappings/realm
//   setEnabled(id, enabled)    PUT    /admin/realms/{realm}/users/{id}  {"enabled": ...}
//   whoami()                   로그인한 관리자 (Keycloak 토큰의 preferred_username, realm 역할)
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
];
const roles = {
  "u-004": ["aim-viewer"],
  "u-005": ["aim-viewer"],
  "u-007": ["aim-admin", "aim-viewer"],
};

const reply = (value) => new Promise((resolve) => setTimeout(() => resolve(structuredClone(value)), 150));
const find = (id) => {
  const user = users.find((item) => item.id === id);
  if (!user) throw new Error(`user not found: ${id}`);
  return user;
};

export const adminApiMock = {
  source: "mock",
  whoami: () => reply({ username: "admin.demo", roles: ["aim-admin"] }),
  listUsers: () => reply(users),
  getRealmRoles: (id) => reply((roles[id] || []).map((name) => ({ name }))),
  addRealmRole: (id, role) => {
    find(id);
    roles[id] = [...new Set([...(roles[id] || []), role])];
    return reply(null);
  },
  removeRealmRole: (id, role) => {
    find(id);
    roles[id] = (roles[id] || []).filter((name) => name !== role);
    return reply(null);
  },
  setEnabled: (id, enabled) => {
    find(id).enabled = enabled;
    return reply(null);
  },
};
