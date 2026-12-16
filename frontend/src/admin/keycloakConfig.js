// Keycloak 설정 (Keycloak 담당자 확인, 2026-12-16). 비밀 값은 넣지 않는다.
export const KEYCLOAK = {
  realm: "aim",
  frontendClientId: "aim-frontend", // 대시보드와 관리자 화면이 같이 쓰는 로그인 Client
  backendClientId: "aim-backend",   // Admin API 호출은 백엔드 경유 권장 (관리 권한을 브라우저에 두지 않기)
};
