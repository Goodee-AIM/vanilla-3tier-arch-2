# Keycloak 로그인 (프론트 1단계)

## 동작
| Keycloak 주소 | 화면 |
|---|---|
| 없음 | 기존과 같음. 빌드: 로그인 숨김 / `npm run dev`: 목업 관리자 |
| 있음 | `/dashboard`·`/admin` 은 로그인 필수: 비로그인이면 바로 Keycloak 로그인 화면으로. 소개(`/`)는 공개 |

- 승인 대기(`aim-pending`)는 승인 대기 화면, Keycloak 연결 실패 시 안내 화면(다시 시도). 헤더에는 로그인 버튼 없음(아이디·역할·로그아웃만).
- 역할은 토큰의 `realm_access.roles` 사용: `aim-admin` 관리자, `aim-user` 일반 사용자, 그 외 승인 대기.
- [관리자 페이지] 버튼은 `aim-admin` 만 보임.
- `/login`: 프론트의 로그인 입구. 로그인돼 있으면 `/dashboard`(또는 `?next=/admin`)로, 아니면 Keycloak 로그인 화면으로 보냄.
- 로그인 방식: Authorization Code + PKCE(S256). 새로고침 시 check-sso로 로그인 상태 복원(`public/silent-check-sso.html`).
- 토큰은 메모리에만 보관, 만료 30초 전 자동 갱신.
- Keycloak 응답이 5초 넘게 없으면 비로그인으로 화면 표시.

## 주소 넣는 곳
`src/admin/keycloakConfig.js` 의 `url` 에 `https://aimw.duckdns.org/keycloak`. 빌드 때 `VITE_KEYCLOAK_URL` 이 있으면 그 값 우선.
12-17 운영 Keycloak 배포 후 입력함. Keycloak이 응답하지 않으면 페이지마다 최대 5초 기다린 뒤 비로그인으로 표시.
realm·client 변경 시 `VITE_KEYCLOAK_REALM`, `VITE_KEYCLOAK_CLIENT_ID`.

## API 호출
`src/auth/session.js` 의 `authFetch(url, options)` 는 로그인 상태면 `Authorization: Bearer <토큰>` 을 붙임.
백엔드 검사(aim-admin 확인)와 관리자 API 연결은 다음 단계.

## Keycloak 설정
Keycloak 쪽 설정값과 인프라 작업은 aim-vpn 저장소 `docs/keycloak.md`.
