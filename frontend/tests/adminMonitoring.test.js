// [변경] 모니터링 페이지(/monitor.html)·Grafana iframe 주소
import assert from "node:assert/strict";
import { test } from "node:test";
import { adminMenuFromPath } from "../src/utils/adminRoute.js";
import { grafanaDashboardUrl, trimTrailingSlash } from "../src/utils/grafana.js";
import { boardFromQuery, grafanaNotice } from "../src/utils/monitorPage.js";

test("monitoring moved out of the admin page; old address opens the first menu", () => {
  assert.equal(adminMenuFromPath("/admin/monitoring"), "users");
});

test("monitor page picks the dashboard from ?view= and falls back to the first", () => {
  const boards = [{ key: "inference" }, { key: "deploy" }];
  assert.equal(boardFromQuery("", boards), "inference");
  assert.equal(boardFromQuery("?view=deploy", boards), "deploy");
  assert.equal(boardFromQuery("?view=evil", boards), "inference");
});

test("grafana notice: none when ok, VPN hint on 404, server message on 5xx or no reply", () => {
  assert.equal(grafanaNotice(200), null);
  assert.match(grafanaNotice(404).text, /VPN/);
  assert.match(grafanaNotice(502).title, /응답하지 않습니다/);
  assert.match(grafanaNotice(0).title, /연결하지 못했습니다/);
  assert.match(grafanaNotice(403).text, /권한/);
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

// [추가] 끝 슬래시 제거 (정규식 버전과 같은 결과)
test("trimTrailingSlash removes only trailing slashes", () => {
  const cases = [["/grafana", "/grafana"], ["/grafana/", "/grafana"], ["/grafana///", "/grafana"], ["/", ""], ["", ""], ["a/b/", "a/b"]];
  for (const [input, expected] of cases) {
    assert.equal(trimTrailingSlash(input), expected);
  }
});
