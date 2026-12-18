// [추가] Grafana 대시보드 iframe 주소 (kiosk: 메뉴·상단바 숨김)
export function grafanaDashboardUrl({ baseUrl = "/grafana", uid, refresh = "30s", from = "now-1h", theme = "light" } = {}) {
  if (!uid) return "";
  const base = baseUrl.replace(/\/+$/, "");
  const q = new URLSearchParams({ orgId: "1", refresh, from, to: "now", timezone: "browser", theme });
  return `${base}/d/${encodeURIComponent(uid)}?${q.toString()}&kiosk`;
}
