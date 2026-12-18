// [추가] 관리자 페이지 모니터링: Grafana 대시보드 (같은 주소 /grafana/ 아래, VPN 전용)
// uid = Grafana 대시보드 주소 /d/<uid>/... 의 <uid>
export const GRAFANA = {
  baseUrl: import.meta.env?.VITE_GRAFANA_URL || "/grafana",
  refresh: "30s",
  from: "now-15m",
  dashboards: [
    { key: "inference", uid: "aim-inference" }, // 추론 모니터링
    { key: "deploy", uid: "aim-nhn-cicd-flow" }, // 배포 흐름
  ],
};
