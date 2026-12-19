// [추가] 작업 기록: GET /api/admin/audit-logs 응답 정리
export function auditList(data) {
  const list = Array.isArray(data) ? data : data?.logs || [];
  return list.map((row) => ({
    id: row.id,
    createdAt: row.created_at || "",
    actorType: row.actor_type || "",
    actorName: row.actor_name || "",
    actorId: row.actor_id || "", // [추가] 사용자 활동은 UUID만 기록
    action: row.action || "",
    // [변경] 대상이 Keycloak 사용자인데 아이디를 못 찾으면(탈퇴·조회 실패) UUID 앞 8자리, 전체는 마우스 올리면
    targetName: row.target_name || (row.target_type === "user" ? (row.target_id || "").slice(0, 8) : row.target_id) || "",
    targetTitle: !row.target_name && row.target_type === "user" ? row.target_id || "" : "",
    result: row.result || "",
    role: /(?:^|\s)role=([\w-]+)/.exec(row.detail || "")?.[1] || "",
    apiPath: /^[A-Z]+ \S+/.exec(row.detail || "")?.[0] || "", // [추가] "기타" 쓰기 API의 메서드·경로
    sourceIp: row.source_ip || "",
    viaVpn: row.via_vpn === true,
  }));
}

// 출발지: VPN이면 "IP (VPN)", 아니면 IP, 없으면 "-"
export function sourceLabel(row) {
  if (row.viaVpn) return row.sourceIp ? `${row.sourceIp} (VPN)` : "VPN"; // [변경] VPN도 실제 IP를 같이 표시
  return row.sourceIp || "-";
}

// [추가] 처리자 표시: 자동 / 관리자 이름 / 사용자 UUID 앞 8자리 / 익명
export function actorLabel(row) {
  if (row.actorType === "system") return { key: "admin.audit.system" };
  if (row.actorName) return { text: row.actorName };
  if (row.actorId) return { text: row.actorId.slice(0, 8), title: row.actorId };
  return { key: "admin.audit.anonymous" };
}

// [추가] 나눠 보기: 전체 / 관리자 / 사용자
export const AUDIT_FILTERS = ["", "admin", "user"];

export function auditQuery(actorType = "") {
  const params = new URLSearchParams({ limit: "200" });
  if (AUDIT_FILTERS.includes(actorType) && actorType) params.set("actor_type", actorType);
  return `/api/admin/audit-logs?${params}`;
}
