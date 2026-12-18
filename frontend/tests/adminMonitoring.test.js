// [추가] 모니터링 메뉴·Grafana iframe 주소
import assert from "node:assert/strict";
import { test } from "node:test";
import { adminMenuFromPath } from "../src/utils/adminRoute.js";
import { grafanaDashboardUrl } from "../src/utils/grafana.js";

test("/admin/monitoring opens the monitoring menu", () => {
  assert.equal(adminMenuFromPath("/admin/monitoring"), "monitoring");
});

test("grafana url uses same-site /grafana path and kiosk mode", () => {
  const url = grafanaDashboardUrl({ baseUrl: "/grafana/", uid: "aim-inference" });
  assert.ok(url.startsWith("/grafana/d/aim-inference?orgId=1&"));
  assert.ok(url.endsWith("&kiosk"));
  assert.ok(url.includes("theme=light"));
});

test("no uid means no iframe", () => {
  assert.equal(grafanaDashboardUrl({ uid: "" }), "");
});
