// [추가] 회원 목록 정리·나눠 보기
import assert from "node:assert/strict";
import { test } from "node:test";
import { adminMenuFromPath } from "../src/utils/adminRoute.js";
import { filterMembers, memberGroup, memberList } from "../src/utils/adminMembers.js";

const rows = memberList({ users: [
  { id: "1", username: "boss", email: "boss@example.com", role: "aim-admin", status: "active", createdTimestamp: 1 },
  { id: "2", username: "kim", lastName: "김", firstName: "민준", role: "aim-user", status: "active", createdTimestamp: 3 },
  { id: "3", username: "new", role: "aim-pending", status: "pending", createdTimestamp: 5 },
  { id: "4", username: "nope", role: "aim-pending", status: "rejected", createdTimestamp: 4 },
] });

test("/admin/members opens the member list", () => {
  assert.equal(adminMenuFromPath("/admin/members"), "members");
});

test("member groups and newest first", () => {
  assert.deepEqual(rows.map(memberGroup), ["admin", "user", "pending", "rejected"]);
  assert.deepEqual(filterMembers(rows).map((u) => u.username), ["new", "nope", "kim", "boss"]);
  assert.deepEqual(filterMembers(rows, "", "admin").map((u) => u.username), ["boss"]);
  assert.deepEqual(filterMembers(rows, "민준").map((u) => u.username), ["kim"]);
  assert.deepEqual(memberList(null), []);
});
