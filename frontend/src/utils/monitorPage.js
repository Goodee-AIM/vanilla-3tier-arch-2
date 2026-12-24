// [추가] 모니터링 페이지(/monitor.html): 주소의 ?view= 값과 Grafana 응답에 따른 안내 문구

// 모르는 값이면 첫 번째 대시보드
export function boardFromQuery(search, dashboards) {
  const view = new URLSearchParams(search || "").get("view");
  return (dashboards.find((item) => item.key === view) || dashboards[0]).key;
}

// 정상이면 null. status 0은 연결 실패 또는 시간 초과
export function grafanaNotice(status) {
  if (status >= 200 && status < 400) return null;
  if (status === 404) return { title: "모니터링 화면을 열 수 없습니다.", text: "VPN에 연결되어 있는지 확인한 뒤 다시 시도해 주세요. (404)" };
  if (status >= 500) return { title: "Grafana가 응답하지 않습니다.", text: `잠시 뒤 다시 시도해 주세요. (${status})` };
  if (status === 0) return { title: "Grafana에 연결하지 못했습니다.", text: "네트워크와 VPN 연결을 확인한 뒤 다시 시도해 주세요." };
  return { title: "모니터링 화면을 열 수 없습니다.", text: `Grafana 접근 권한을 확인해 주세요. (${status})` };
}
