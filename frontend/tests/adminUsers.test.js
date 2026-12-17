import assert from "node:assert/strict";
import { test } from "node:test";
import { adminMenuFromPath, isAdminRoute } from "../src/utils/adminRoute.js";
import { isLoginRoute, loginNext, shouldRenderDashboard } from "../src/utils/entryRoute.js";
import { displayName, filterUsers, pendingList } from "../src/utils/adminUsers.js";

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

test("/login is the login entry; next only allows same-site paths", () => {
  assert.equal(isLoginRoute("/login"), true);
  assert.equal(isLoginRoute("/login/"), true);
  assert.equal(isLoginRoute("/loginx"), false);
  assert.equal(isLoginRoute("/keycloak/realms/aim"), false);
  assert.equal(loginNext(""), "/dashboard");
  assert.equal(loginNext("?next=/admin"), "/admin");
  assert.equal(loginNext("?next=https://evil.example"), "/dashboard");
  assert.equal(loginNext("?next=//evil.example"), "/dashboard");
  assert.equal(loginNext("?next=/\\evil.example"), "/dashboard");
});

test("pending list accepts an array or { users } and fills missing fields", () => {
  const raw = { id: "a", username: "kim", createdTimestamp: 5 };
  assert.deepEqual(pendingList([raw]), pendingList({ users: [raw] }));
  assert.deepEqual(pendingList(null), []);
  const [user] = pendingList([{ id: "b", username: "lee", emailVerified: false }]);
  assert.equal(user.email, "");
  assert.equal(user.emailVerified, false);
  assert.equal(user.createdTimestamp, 0);
});

test("search and newest first", () => {
  const users = pendingList([
    { id: "a", username: "alpha", lastName: "김", firstName: "민준", createdTimestamp: 1 },
    { id: "b", username: "beta", createdTimestamp: 2 },
  ]);
  assert.deepEqual(filterUsers(users).map((u) => u.id), ["b", "a"]);
  assert.deepEqual(filterUsers(users, "ALP").map((u) => u.id), ["a"]);
  assert.deepEqual(filterUsers(users, "김민준").map((u) => u.id), ["a"]);
  assert.equal(displayName(users[0]), "김민준");
});

test("admin menu comes from the path and falls back to user access", () => {
  assert.equal(adminMenuFromPath("/admin"), "users");
  assert.equal(adminMenuFromPath("/admin/users"), "users");
  assert.equal(adminMenuFromPath("/admin/unknown/"), "users");
});
