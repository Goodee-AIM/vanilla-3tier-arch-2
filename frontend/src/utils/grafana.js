// [추가] Grafana 대시보드 iframe 주소 (kiosk: 메뉴·상단바 숨김)
export function grafanaDashboardUrl({ baseUrl = "/grafana", uid, refresh = "30s", from = "now-1h", theme = "light" } = {}) {
  if (!uid) return "";
  const base = trimTrailingSlash(baseUrl); // [변경] 정규식 대신 반복문 (SonarQube 느린 정규식 지적)
  const q = new URLSearchParams({ orgId: "1", refresh, from, to: "now", timezone: "browser", theme });
  return `${base}/d/${encodeURIComponent(uid)}?${q.toString()}&kiosk`;
}

// [추가] 끝의 "/"를 모두 지움 ("/grafana//" → "/grafana"). 정규식 /\/+$/ 와 같은 결과
export function trimTrailingSlash(value) {
  let end = value.length;
  while (end > 0 && value[end - 1] === "/") {
    end--;
  }
  return value.slice(0, end);
}
