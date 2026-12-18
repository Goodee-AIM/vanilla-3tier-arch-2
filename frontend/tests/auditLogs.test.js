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
  assert.equal(sourceLabel(row), "VPN");
  assert.deepEqual(auditList(null), []);
});

test("source shows IP when not VPN and dash when missing", () => {
  const [ip, none] = auditList([{ id: 1, source_ip: "10.10.1.52" }, { id: 2, target_id: "u2" }]);
  assert.equal(sourceLabel(ip), "10.10.1.52");
  assert.equal(sourceLabel(none), "-");
  assert.equal(none.targetName, "u2");
  assert.equal(none.role, "");
});
