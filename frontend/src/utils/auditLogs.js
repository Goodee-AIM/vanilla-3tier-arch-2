// [추가] 작업 기록: GET /api/admin/audit-logs 응답 정리
export function auditList(data) {
  const list = Array.isArray(data) ? data : data?.logs || [];
  return list.map((row) => ({
    id: row.id,
    createdAt: row.created_at || "",
    actorType: row.actor_type || "",
    actorName: row.actor_name || "",
    actorId: row.actor_id || "", // [추가] 사용자 활동은 UUID만 기록
    action: actionOf(row), // [변경] 예전 "기타" IoT 초기화 기록도 IoT 데이터 초기화로 표시
    // [변경] 대상이 Keycloak 사용자인데 아이디를 못 찾으면(탈퇴·조회 실패) UUID 앞 8자리, 전체는 마우스 올리면
    targetName: row.target_name || (row.target_type === "user" ? (row.target_id || "").slice(0, 8) : row.target_id) || "",
    targetTitle: !row.target_name && row.target_type === "user" ? row.target_id || "" : "",
    result: row.result || "",
    role: /(?:^|\s)role=([\w-]+)/.exec(row.detail || "")?.[1] || "",
    apiPath: actionOf(row) === "api.other" ? /^[A-Z]+ \S+/.exec(row.detail || "")?.[0] || "" : "", // [변경] "기타"일 때만 메서드·경로
    sourceIp: row.source_ip || "",
    viaVpn: row.via_vpn === true,
    measurementId: measurementIdOf(row), // [추가] 업로드·재시도·재생 추론이면 추론 번호(상세 팝업)
    files: uploadFiles(row.detail), // [추가] 업로드 파일 이름·크기
  }));
}

// [추가] IoT 측정 데이터 초기화: 새 기록은 iot.reset, 예전 기록은 "기타 POST /api/measurements/iot-batches/reset"
function actionOf(row) {
  if (row.action === "api.other" && /^POST \/api\/measurements\/iot-batches\/reset\s/.test(row.detail || "")) return "iot.reset";
  return row.action || "";
}

// [추가] 상세 팝업을 여는 작업과 추론 번호
const MEASUREMENT_ACTIONS = new Set(["measurement.upload", "measurement.retry", "measurement.replay"]);

function measurementIdOf(row) {
  if (!MEASUREMENT_ACTIONS.has(row.action) || row.target_type !== "measurement") return "";
  return /^\d+$/.test(String(row.target_id ?? "")) ? String(row.target_id) : "";
}

// [추가] 업로드 기록 detail(JSON) → { image: {name, size}, sensor: {name, size} }. 예전 기록("http=201")이면 null
export function uploadFiles(detail) {
  if (typeof detail !== "string" || !detail.startsWith("{")) return null;
  try {
    const data = JSON.parse(detail);
    const item = (value) => (Array.isArray(value) ? { name: value[0] || "", size: Number.isInteger(value[1]) ? value[1] : null } : null);
    return { image: item(data.image), sensor: item(data.sensor) };
  } catch {
    return null;
  }
}

// [추가] 파일 크기 표시
export function formatBytes(size) {
  if (!Number.isInteger(size) || size < 0) return "";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

// [추가] 처리 상태: 대기 / 완료 / 실패
export function measurementState(status) {
  if (status === "completed") return "completed";
  if (status === "failed") return "failed";
  return "waiting";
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
