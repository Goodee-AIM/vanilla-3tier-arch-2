// 관리자 API. 백엔드(/api/admin/)가 Keycloak을 대신 호출. Keycloak 주소가 없는 개발 서버에서는 목업
import { API_BASE } from "../dashboardConfig.js";
import { authFetch, isMockMode } from "../auth/session.js";
import { pendingList } from "../utils/adminUsers.js";
import { memberList } from "../utils/adminMembers.js"; // [추가] 회원 목록
import { auditList, auditQuery } from "../utils/auditLogs.js"; // [추가] 작업 기록
import { adminApiMock } from "./adminApiMock.js";

async function call(method, path, body) {
  const response = await authFetch(new URL(path, API_BASE), {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const text = await response.text();
  return text ? JSON.parse(text) : null;
}

const userPath = (id, action) => `/api/admin/users/${encodeURIComponent(id)}/${action}`;

const backendApi = {
  listPending: () => call("GET", "/api/admin/users/pending").then(pendingList),
  listMembers: () => call("GET", "/api/admin/users").then(memberList), // [추가] 회원 목록
  approve: (id, role) => call("POST", userPath(id, "approve"), { role }),
  reject: (id) => call("POST", userPath(id, "reject")),
  listAudit: (actorType) => call("GET", auditQuery(actorType)).then(auditList), // [변경] 관리자/사용자 나눠 보기
  listConfirmedAlerts: () => call("GET", "/api/monitoring/alerts?include_previous=true&read_status=read&limit=500").then((data) => data?.items || []), // [추가] 알림 확인 기록의 대상 표시
  getMeasurement: (id) => call("GET", `/api/admin/measurements/${encodeURIComponent(id)}`), // [추가] 작업 기록 상세
};

export const adminApi = isMockMode() ? adminApiMock : backendApi;
