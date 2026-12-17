# 관리자 화면 (/admin)

왼쪽 메뉴가 있는 관리자 화면. 메뉴는 사용자 권한 관리(가입 승인) 하나. 현재 목업 데이터로 동작하고, Keycloak 연동은 다음 단계.

## VPN 전용 (2026-12-17 결정)
- 주소: `http://admin.aim.internal/admin` (VPN 연결 필요)
- `nginx.conf`: Host가 `admin.aim.internal`이 아니면 `/admin` 404 → 공개 주소(aimw.duckdns.org)에서는 열리지 않음
- 헤더 [관리자 페이지] 버튼: 빌드 결과물은 `http://admin.aim.internal/admin`, 개발 서버는 `/admin` (`dashboardConfig.js` `ADMIN_URL`, `VITE_ADMIN_URL`로 변경 가능)
- 목업 데이터는 개발 서버에서만 사용, 빌드 결과물에는 들어가지 않음 (`src/admin/adminApi.js`)
- VPN 입구(DNS, server-ci Nginx → 프론트 NodePort)는 aim-vpn 저장소에서 관리
- 화면만 막은 것. Keycloak 연동 때 관리자 API도 `aim-admin` 토큰 + VPN 출발지로 제한

## 진입
- 대시보드·알림 이력 헤더의 [관리자 페이지] 버튼 → `/admin` (`aim-admin`일 때만 표시)
- 관리자 화면 헤더의 [전체 모니터링으로] → `/dashboard`
- 메뉴 경로: `/admin/users`. 메뉴 추가 시 `src/utils/adminRoute.js`의 `ADMIN_MENUS`와 `admin.menu.*` 키 추가
- 헤더 오른쪽 로그인 상태: 아이디, 역할(관리자/일반 사용자), [로그아웃]. 비로그인 시 [로그인]
- 로그인 정보: `src/auth/session.js`. Keycloak 연동 전에는 `npm run dev`에서만 `aim-admin` 목업 사용자(로그아웃·로그인은 sessionStorage로 흉내). 빌드 결과물에서는 로그인 상태·[로그인]·[관리자 페이지] 버튼이 보이지 않고 `/admin`은 권한 없음으로 표시

## Keycloak 설정
| 항목 | 값 |
|---|---|
| Realm | `aim` |
| Frontend Client | `aim-frontend` (대시보드, /admin 공용) |
| Backend Client | `aim-backend` |
| 일반 사용자 Role | `aim-user` |
| 관리자 Role | `aim-admin` |
| 승인 대기 Role / Group | `aim-pending` / `pending-members` |

## 상태
| 상태 | 조건 |
|---|---|
| 차단 | `enabled=false` |
| 승인 | `aim-user` 또는 `aim-admin` 보유 |
| 대기 | 그 외 |

## 동작
| 버튼 | 처리 |
|---|---|
| 승인 | 선택한 Role(`aim-user`/`aim-admin`) 부여 → `aim-pending` 제거 → `pending-members` 제거 |
| 거절, 차단 | `enabled=false` (계정·Role·Group 유지) |
| 회수 | `aim-pending`, `pending-members` 부여 → 승인 Role 제거 |
| 해제 | `enabled=true` |

`aim-admin` 계정은 회수·차단 버튼 없음. 회수 방식과 거절 방식은 Keycloak 담당자 확인 필요.

## 파일
- `src/aim-ui/pages/AdminPage.jsx`(메뉴 레이아웃), `src/aim-ui/components/AdminUsers.jsx`(사용자 권한 관리), `src/aim-ui/styles/admin.css`
- `src/auth/session.js`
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
- `src/admin/adminApiKeycloak.js` 작성 후 `adminApi.js` import 교체 (함수: `whoami`, `listUsers`, `getRealmRoles`, `addRealmRole`, `removeRealmRole`, `getUserGroups`, `addToGroup`, `removeFromGroup`, `setEnabled`)
- `src/auth/session.js`의 `getSession`, `login`, `logout`, `canLogin`을 `aim-frontend` 로그인으로 교체. `aim-admin`만 접근
- Admin API는 `aim-backend` 경유 (서비스 계정 `view-users`, `manage-users`)
- 공개 입구에서 `/admin` 접근 제한 여부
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
