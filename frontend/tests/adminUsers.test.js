import assert from "node:assert/strict";
import { test } from "node:test";
import { adminMenuFromPath, isAdminRoute } from "../src/utils/adminRoute.js";
import { shouldRenderDashboard } from "../src/utils/entryRoute.js";
import {
  approvedRoles, availableActions, countByStatus, filterUsers, isUnassigned, userStatus,
} from "../src/utils/adminUsers.js";

const user = (over) => ({ id: "x", username: "u", email: "u@example.com", enabled: true, roles: [], groups: [], createdTimestamp: 0, ...over });

test("only /admin paths open the admin page; existing routes are unchanged", () => {
  assert.equal(isAdminRoute("/admin"), true);
  assert.equal(isAdminRoute("/admin/"), true);
  assert.equal(isAdminRoute("/admin/users"), true);
  assert.equal(isAdminRoute("/"), false);
  assert.equal(isAdminRoute("/dashboard"), false);
  assert.equal(isAdminRoute("/administrator"), false);
  assert.equal(shouldRenderDashboard("/"), false);
  assert.equal(shouldRenderDashboard("/dashboard"), true);
});

test("status: disabled wins, then aim-user/aim-admin means approved, otherwise pending", () => {
  assert.equal(userStatus(user({ groups: ["pending-members"] })), "pending");
  assert.equal(userStatus(user({ roles: ["aim-pending"], groups: ["pending-members"] })), "pending");
  assert.equal(userStatus(user({ roles: ["aim-pending", "aim-user"] })), "approved");
  assert.equal(userStatus(user({ roles: ["aim-user"] })), "approved");
  assert.equal(userStatus(user({ roles: ["aim-admin"] })), "approved");
  assert.equal(userStatus(user({ roles: ["default-roles-aim", "offline_access"] })), "pending");
  assert.equal(userStatus(user({ enabled: false, roles: ["aim-user"] })), "disabled");
});

test("approvedRoles ignores Keycloak default roles; unassigned = pending without the group", () => {
  assert.deepEqual(approvedRoles(user({ roles: ["default-roles-aim", "aim-user"] })), ["aim-user"]);
  assert.equal(isUnassigned(user({})), true);
  assert.equal(isUnassigned(user({ groups: ["pending-members"] })), false);
  assert.equal(isUnassigned(user({ roles: ["aim-pending"] })), false);
  assert.equal(isUnassigned(user({ roles: ["aim-user"] })), false);
});

test("admins cannot be revoked or blocked from the page", () => {
  assert.deepEqual(availableActions(user({ groups: ["pending-members"] })), ["approve", "reject"]);
  assert.deepEqual(availableActions(user({ roles: ["aim-user"] })), ["revoke", "reject"]);
  assert.deepEqual(availableActions(user({ roles: ["aim-admin"] })), []);
  assert.deepEqual(availableActions(user({ enabled: false })), ["enable"]);
});

test("filter by tab and search, newest first, and count by status", () => {
  const users = [
    user({ id: "a", username: "alpha", groups: ["pending-members"], createdTimestamp: 1 }),
    user({ id: "b", username: "beta", groups: ["pending-members"], createdTimestamp: 2 }),
    user({ id: "c", username: "gamma", roles: ["aim-user"] }),
  ];
  assert.deepEqual(filterUsers(users, "pending").map((u) => u.id), ["b", "a"]);
  assert.deepEqual(filterUsers(users, "pending", "ALP").map((u) => u.id), ["a"]);
  assert.deepEqual(countByStatus(users), { pending: 2, approved: 1, disabled: 0 });
});

test("admin menu comes from the path and falls back to user access", () => {
  assert.equal(adminMenuFromPath("/admin"), "users");
  assert.equal(adminMenuFromPath("/admin/users"), "users");
  assert.equal(adminMenuFromPath("/admin/mail"), "users");
  assert.equal(adminMenuFromPath("/admin/unknown/"), "users");
});

test("public nginx serves /admin only for the VPN host", async () => {
  const { readFileSync } = await import("node:fs");
  const conf = readFileSync(new URL("../nginx.conf", import.meta.url), "utf8");
  const block = conf.match(/location \^~ \/admin \{[\s\S]*?\n {4}\}/)?.[0];
  assert.ok(block, "admin location block is missing");
  assert.match(block, /\$host != "admin\.aim\.internal"/);
  assert.match(block, /return 404;/);
  assert.ok(conf.indexOf("location ^~ /admin") < conf.indexOf("location / {"));
});
