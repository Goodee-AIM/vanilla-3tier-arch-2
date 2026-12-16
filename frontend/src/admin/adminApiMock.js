// 가짜 데이터 계층 (Keycloak 연결 전).
// 함수 이름과 반환 형식을 Keycloak Admin REST API(realm "aim")에 맞춰 두었습니다.
// Keycloak 연결 시 같은 함수를 가진 adminApiKeycloak.js를 만들고 adminApi.js의 import만 바꿉니다.
//   whoami()                      로그인한 관리자 (aim-frontend 토큰의 preferred_username, realm 역할)
//   listUsers()                   GET    /admin/realms/aim/users
//   getRealmRoles(id)             GET    /admin/realms/aim/users/{id}/role-mappings/realm
//   addRealmRole(id, role)        POST   /admin/realms/aim/users/{id}/role-mappings/realm   [{id, name}]
//   removeRealmRole(id, role)     DELETE /admin/realms/aim/users/{id}/role-mappings/realm   [{id, name}]
//   getUserGroups(id)             GET    /admin/realms/aim/users/{id}/groups
//   addToGroup(id, group)         PUT    /admin/realms/aim/users/{id}/groups/{groupId}
//   removeFromGroup(id, group)    DELETE /admin/realms/aim/users/{id}/groups/{groupId}
//   setEnabled(id, enabled)       PUT    /admin/realms/aim/users/{id}  {"enabled": ...}
// (group은 이름으로 받는다. 실제 구현에서는 GET /admin/realms/aim/groups?search=<이름> 으로 id를 찾는다.)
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
  source: "mock",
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
