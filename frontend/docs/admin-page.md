# 관리자 화면 (/admin)

왼쪽 메뉴가 있는 관리자 화면. 메뉴는 가입 승인 하나. 승인 대기 회원을 승인(일반 사용자/관리자 선택)하거나 거절한다. 권한 회수·변경은 범위 밖(12-17 Keycloak 담당 합의).

## VPN 전용 (2026-12-17 결정)
- 주소: `https://aimw.duckdns.org/admin` (공개와 같음)
- VPN 사용자만 열림: 내부 DNS가 server-lb 사설 IP를 알려주고, server-lb Nginx가 `/admin`, `/api/admin/`을 VPN 출발지만 허용. 설정은 aim-vpn 저장소 `docs/admin-access.md`
- 목업 데이터는 Keycloak 주소가 없는 개발 서버에서만 사용 (`src/admin/adminApi.js`)
- 관리자 API(`/api/admin/`)는 백엔드에서 `aim-admin` 검사

## 진입
- 대시보드·알림 이력 헤더의 [관리자 페이지] 버튼 → `/admin` (`aim-admin`일 때만 표시)
- 관리자 화면 헤더의 [전체 모니터링으로] → `/dashboard`
- 메뉴 경로: `/admin/users`. 메뉴 추가 시 `src/utils/adminRoute.js`의 `ADMIN_MENUS`와 `admin.menu.*` 키 추가
- 헤더 오른쪽 로그인 상태: 아이디, 역할(관리자/일반 사용자/승인 대기), [로그아웃]. 비로그인 시 [로그인]
- 로그인: `docs/keycloak-login.md`

## Keycloak 설정 (Keycloak 담당, 12-17)
| 항목 | 값 |
|---|---|
| Realm | `aim` |
| Frontend Client | `aim-frontend` (Public, PKCE S256) |
| Backend Client | `aim-backend` (서비스 계정, Fine-Grained Admin Permissions) |
| 그룹 → 역할 | `pending-members` → `aim-pending`, `approved-users` → `aim-user`, `approved-admins` → `aim-admin` |

## 동작
| 버튼 | 백엔드 API | 처리 (백엔드) |
|---|---|---|
| 목록 | `GET /api/admin/users/pending` | 승인 대기 회원 |
| 승인 | `POST /api/admin/users/{id}/approve` 본문 `{"role": "aim-user"}` 또는 `aim-admin` | 승인 그룹 추가, `pending-members` 제거 |
| 거절 | `POST /api/admin/users/{id}/reject` | `enabled=false` (미구현) |

요청에는 `Authorization: Bearer <토큰>`이 붙는다. 승인 본문 형식과 거절 API 주소는 백엔드 담당 확인 필요.

## 파일
- `src/aim-ui/pages/AdminPage.jsx`(메뉴 레이아웃), `src/aim-ui/components/AdminUsers.jsx`(가입 승인), `src/aim-ui/styles/admin.css`
- `src/auth/session.js`, `src/auth/authConfig.js`
- `src/hooks/useAdminUsers.js`
- `src/admin/adminApi.js`, `adminApiMock.js`, `keycloakConfig.js`
- `src/utils/adminUsers.js`, `src/utils/adminRoute.js`
- `tests/adminUsers.test.js`
- 기존 파일 수정: `src/main.jsx`(/admin 분기), `src/aim-ui/components/shared.jsx`(헤더 [관리자 페이지] 버튼, 로그인 상태), 새 파일 `src/aim-ui/styles/user-status.css`, `src/i18n/locales/ko.json`, `en.json`(`admin`, `header.admin`·`login`·`logout`·`roleAdmin`·`roleUser` 키)

## 실행
```bash
npm ci
node --test tests/*.test.js
npm run dev   # http://localhost:5173/admin
```

## 대시보드 [분석 시작] 버튼 (2026-12-16)
- 화면에서만 숨김. 코드(`RestartMonitoringButton.jsx`)와 서버 API(`POST /api/monitoring/restart`)는 그대로
- 다시 표시: 빌드 시 `VITE_SHOW_RESTART_BUTTON=1` (`src/dashboardConfig.js` `SHOW_RESTART_BUTTON`)
- 버튼을 숨겨도 API는 열려 있음. 권한 제한은 Keycloak 연동 때 검토

## 다음 단계
- 백엔드: 거절 API, `/api/admin/` 토큰·`aim-admin` 검사
- 가입·승인 알림 메일 (Gmail SMTP)

## 다음 단계: Grafana 패널 (2026-12-16 결정, 미구현)
관리자 페이지에 모니터링 메뉴를 추가하고 Grafana 패널 몇 개를 iframe으로 넣는다 (대시보드 전체가 아닌 패널 단위, `/d-solo/<대시보드 uid>?panelId=<id>`).

| 조건 | 내용 |
|---|---|
| 로그인 | Grafana를 Keycloak SSO(Generic OAuth, realm `aim`)로 연결. 관리자 페이지 로그인과 같은 계정 |
| iframe 허용 | `grafana.ini` `[security] allow_embedding = true`, CSP `frame-ancestors`는 관리자 페이지 주소만 허용 |
| 접근 범위 | 관리자 페이지와 Grafana 모두 VPN 전용 |
| 패널 주소 | 대시보드·패널 uid 고정 (대시보드를 다시 만들어도 주소 유지) |

- 메뉴 추가: `src/utils/adminRoute.js` `ADMIN_MENUS`, `admin.menu.*` 키
- 패널 주소는 코드 설정 파일로 분리 (비밀 값 없음)
- Grafana 설정 변경은 k8s 담당자와 협의

## 작업 기록 (1218a)
- 메뉴 `/admin/audit`. 승인·거절·가입 신청을 최신순으로 표시. 출발지가 VPN이면 "VPN"
- API `GET /api/admin/audit-logs` (백엔드 aim-backend-1218a 필요). 개발 서버에선 목업

## 승인 대기 화면 (1218b)
- 로그인했지만 승인 전(aim-pending 또는 승인 역할 없음)이면 대시보드 대신 승인 대기 화면
- 1분마다(탭으로 돌아올 때도) 토큰을 새로 받아 역할 확인 → 승인되면 자동으로 대시보드
- 연속 2번 실패(거절=계정 비활성화, 또는 세션 만료)면 "로그인할 수 없습니다" + 확인(로그아웃)
- 비로그인 사용자는 기존 그대로
