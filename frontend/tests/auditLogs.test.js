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
