// Keycloak 연동 전: 개발 서버에서만 목업 사용, 빌드 결과물에는 목업 데이터를 넣지 않음
import { adminApiMock } from "./adminApiMock.js";

const notConnected = () => Promise.reject(new Error("Keycloak not connected"));

export const adminApi = import.meta.env.DEV ? adminApiMock : {
  whoami: notConnected,
  listUsers: notConnected,
  getRealmRoles: notConnected,
  addRealmRole: notConnected,
  removeRealmRole: notConnected,
  getUserGroups: notConnected,
  addToGroup: notConnected,
  removeFromGroup: notConnected,
  setEnabled: notConnected,
};
