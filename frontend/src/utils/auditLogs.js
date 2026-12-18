// [추가] 작업 기록: GET /api/admin/audit-logs 응답 정리
export function auditList(data) {
  const list = Array.isArray(data) ? data : data?.logs || [];
  return list.map((row) => ({
    id: row.id,
    createdAt: row.created_at || "",
    actorType: row.actor_type || "",
    actorName: row.actor_name || "",
    action: row.action || "",
    targetName: row.target_name || row.target_id || "",
    result: row.result || "",
    role: /(?:^|\s)role=([\w-]+)/.exec(row.detail || "")?.[1] || "",
    sourceIp: row.source_ip || "",
    viaVpn: row.via_vpn === true,
  }));
}

// 출발지: VPN이면 "VPN", 아니면 IP, 없으면 "-"
export function sourceLabel(row) {
  if (row.viaVpn) return "VPN";
  return row.sourceIp || "-";
}
