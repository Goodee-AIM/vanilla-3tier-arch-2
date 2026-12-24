// [추가] 작업 기록 응답 정리·출발지 표시
import assert from "node:assert/strict";
import { test } from "node:test";
import { adminMenuFromPath } from "../src/utils/adminRoute.js";
import { auditList, sourceLabel } from "../src/utils/auditLogs.js";

test("/admin/audit opens the activity log menu", () => {
  assert.equal(adminMenuFromPath("/admin/audit"), "audit");
  assert.equal(adminMenuFromPath("/admin/unknown"), "users");
});

test("audit list reads { logs } and pulls role out of detail", () => {
  const [row] = auditList({ logs: [{
    id: 1, created_at: "2026-12-18T01:00:00Z", actor_type: "admin", actor_name: "boss",
    action: "user.approve", target_id: "u1", target_name: "kim", result: "success",
    detail: "role=aim-admin http=409", source_ip: "10.10.1.77", via_vpn: true,
  }] });
  assert.equal(row.role, "aim-admin");
  assert.equal(row.targetName, "kim");
  assert.equal(sourceLabel(row), "10.10.1.77 (VPN)");
  assert.deepEqual(auditList(null), []);
});

test("source shows IP when not VPN and dash when missing", () => {
  const [ip, none] = auditList([{ id: 1, source_ip: "10.10.1.52" }, { id: 2, target_id: "u2" }]);
  assert.equal(sourceLabel(ip), "10.10.1.52");
  assert.equal(sourceLabel(none), "-");
  assert.equal(none.targetName, "u2");
  assert.equal(none.role, "");
});

// [추가] 사용자 활동 표시
import { actorLabel, auditQuery } from "../src/utils/auditLogs.js";

test("actor: admin name, user UUID prefix, anonymous, system", () => {
  const [admin, user, anon, system] = auditList([
    { id: 1, actor_type: "admin", actor_name: "boss" },
    { id: 2, actor_type: "user", actor_id: "5f0c2a9e-1b7d-4c1e-9a55-2f1e0c6d8b11" },
    { id: 3, actor_type: "user" },
    { id: 4, actor_type: "system" },
  ]);
  assert.deepEqual(actorLabel(admin), { text: "boss" });
  assert.deepEqual(actorLabel(user), { text: "5f0c2a9e", title: "5f0c2a9e-1b7d-4c1e-9a55-2f1e0c6d8b11" });
  assert.deepEqual(actorLabel(anon), { key: "admin.audit.anonymous" });
  assert.deepEqual(actorLabel(system), { key: "admin.audit.system" });
});

test("other write API keeps method and path; filter query", () => {
  const [row] = auditList([{ id: 1, action: "api.other", detail: "POST /api/alerts http=200" }]);
  assert.equal(row.apiPath, "POST /api/alerts");
  assert.equal(auditQuery(""), "/api/admin/audit-logs?limit=200");
  assert.equal(auditQuery("user"), "/api/admin/audit-logs?limit=200&actor_type=user");
  assert.equal(auditQuery("evil"), "/api/admin/audit-logs?limit=200");
});

// [추가] 대상 표시
test("user target: name, else UUID prefix with full title; other targets unchanged", () => {
  const [named, unnamed, measurement] = auditList([
    { id: 1, target_type: "user", target_id: "5f0c2a9e-1b7d-4c1e-9a55-2f1e0c6d8b11", target_name: "testuser" },
    { id: 2, target_type: "user", target_id: "5f0c2a9e-1b7d-4c1e-9a55-2f1e0c6d8b11" },
    { id: 3, target_type: "measurement", target_id: "1042" },
  ]);
  assert.equal(named.targetName, "testuser");
  assert.equal(named.targetTitle, "");
  assert.equal(unnamed.targetName, "5f0c2a9e");
  assert.equal(unnamed.targetTitle, "5f0c2a9e-1b7d-4c1e-9a55-2f1e0c6d8b11");
  assert.equal(measurement.targetName, "1042");
});

test("source shows VPN alone when VPN row has no IP", () => {
  const [row] = auditList([{ id: 1, via_vpn: true }]);
  assert.equal(sourceLabel(row), "VPN");
});

// [추가] 업로드·추론 상세 팝업
import { formatBytes, measurementState, uploadFiles } from "../src/utils/auditLogs.js";

test("measurement rows get id and files; old and other rows do not", () => {
  const [upload, old, approve] = auditList([
    { id: 1, action: "measurement.upload", target_type: "measurement", target_id: "42",
      detail: '{"http": 201, "image": ["a.png", 2048], "sensor": ["s.csv", null]}' },
    { id: 2, action: "measurement.upload", detail: "http=201" },
    { id: 3, action: "user.approve", target_type: "user", target_id: "42" },
  ]);
  assert.equal(upload.measurementId, "42");
  assert.deepEqual(upload.files, { image: { name: "a.png", size: 2048 }, sensor: { name: "s.csv", size: null } });
  assert.equal(old.measurementId, "");
  assert.equal(old.files, null);
  assert.equal(approve.measurementId, "");
  assert.equal(uploadFiles("{broken"), null);
});

test("bytes and state labels", () => {
  assert.equal(formatBytes(512), "512 B");
  assert.equal(formatBytes(2048), "2.0 KB");
  assert.equal(formatBytes(1203344), "1.1 MB");
  assert.equal(formatBytes(null), "");
  assert.equal(measurementState("completed"), "completed");
  assert.equal(measurementState("failed"), "failed");
  assert.equal(measurementState("predicting"), "waiting");
  assert.equal(measurementState("ready"), "waiting");
});

// [추가] IoT 데이터 초기화: 새 기록(iot.reset)과 예전 "기타" 기록 모두 같은 이름
test("iot reset rows get their own action, old other rows too", () => {
  const [fresh, old, other] = auditList([
    { id: 1, action: "iot.reset", detail: "http=200" },
    { id: 2, action: "api.other", detail: "POST /api/measurements/iot-batches/reset http=200" },
    { id: 3, action: "api.other", detail: "POST /api/alerts http=200" },
  ]);
  assert.equal(fresh.action, "iot.reset");
  assert.equal(old.action, "iot.reset");
  assert.equal(old.apiPath, "");
  assert.equal(other.action, "api.other");
  assert.equal(other.apiPath, "POST /api/alerts");
});

// [추가] 알림 확인은 이름으로, 나머지 "기타"는 [기타]를 고를 때만
import { visibleRows } from "../src/utils/auditLogs.js";

test("alert confirmations get a name; remaining other rows only show in the other filter", () => {
  const rows = auditList([
    { id: 1, action: "api.other", detail: "PATCH /api/monitoring/alerts/monitoring:420/acknowledge http=200" },
    { id: 2, action: "api.other", detail: "POST /api/dns/outage http=200" },
    { id: 3, action: "measurement.upload", target_type: "measurement", target_id: "817" },
  ]);
  assert.equal(rows[0].action, "alert.acknowledge");
  assert.equal(rows[0].targetName, "420");
  assert.equal(rows[0].apiPath, "");
  assert.deepEqual(visibleRows(rows).map((row) => row.id), [1, 3]);
  assert.deepEqual(visibleRows(rows, "user").map((row) => row.id), [1, 3]);
  assert.deepEqual(visibleRows(rows, "other").map((row) => row.id), [2]);
  assert.equal(auditQuery("other"), "/api/admin/audit-logs?limit=200");
});

// [추가] 알림 확인 기록의 대상: 번호와 확인 시각이 모두 맞을 때만 알림 정보 표시
import { alertTarget } from "../src/utils/auditLogs.js";

test("alert confirmation target shows set, level and wear only for the same alert", () => {
  const [row, upload] = auditList([
    { id: 1, action: "api.other", created_at: "2026-12-23T09:43:48Z", detail: "PATCH /api/monitoring/alerts/monitoring:420/acknowledge http=200" },
    { id: 2, action: "measurement.upload", target_type: "measurement", target_id: "420" },
  ]);
  const alert = { id: "monitoring:420", set_number: 7, level: "danger", judged_wear_um: "203.456", detail_confirmed_at: "2026-12-23T09:43:47+00:00" };
  assert.equal(row.alertId, "420");
  assert.deepEqual(alertTarget(row, [alert]), { set: 7, level: "danger", wear: "203.46 µm" });
  assert.equal(alertTarget(row, [{ ...alert, detail_confirmed_at: "2026-12-20T09:43:47+00:00" }]), null);
  assert.equal(alertTarget(row, [{ ...alert, detail_confirmed_at: null }]), null);
  assert.equal(alertTarget(row, []), null);
  assert.equal(upload.alertId, "");
  assert.equal(alertTarget(upload, [alert]), null);
});
