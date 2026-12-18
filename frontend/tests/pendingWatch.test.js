// [추가] 승인 대기 화면 판정
import assert from "node:assert/strict";
import { test } from "node:test";
import { isPendingRoles } from "../src/auth/authConfig.js";
import { nextStep } from "../src/utils/pendingWatch.js";

test("pending = aim-pending or no approved role (same as backend)", () => {
  assert.equal(isPendingRoles(["aim-pending"]), true);
  assert.equal(isPendingRoles(["aim-pending", "aim-user"]), true);
  assert.equal(isPendingRoles([]), true);
  assert.equal(isPendingRoles(["offline_access"]), true);
  assert.equal(isPendingRoles(["aim-user"]), false);
  assert.equal(isPendingRoles(["aim-admin"]), false);
});

test("approved role moves to dashboard, still pending waits", () => {
  const ok = (roles) => ({ ok: true, session: { roles } });
  assert.deepEqual(nextStep(ok(["aim-user"]), 0, isPendingRoles), { action: "approved", failures: 0 });
  assert.deepEqual(nextStep(ok(["aim-pending"]), 1, isPendingRoles), { action: "wait", failures: 0 });
});

test("one failure waits (network blip), two in a row ends (rejected or expired)", () => {
  const fail = { ok: false, session: null };
  const first = nextStep(fail, 0, isPendingRoles);
  assert.deepEqual(first, { action: "wait", failures: 1 });
  assert.deepEqual(nextStep(fail, first.failures, isPendingRoles), { action: "ended", failures: 2 });
});
