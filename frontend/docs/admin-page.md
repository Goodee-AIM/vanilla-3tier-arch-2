# 관리자 화면 (/admin)

왼쪽 메뉴가 있는 관리자 화면. 첫 메뉴는 사용자 권한 관리(가입 승인). 현재 목업 데이터로 동작하고, Keycloak 연동은 다음 단계.

## 진입
- 대시보드·알림 이력 헤더의 [관리자] 버튼 → `/admin` (`aim-admin`일 때만 표시)
- 관리자 화면 헤더의 [전체 모니터링으로] → `/dashboard`
- 메뉴 경로: `/admin/users`. 메일 설정, 작업 기록은 자리만 있음
- 로그인 정보: `src/auth/session.js`. Keycloak 연동 전에는 `npm run dev`에서만 `aim-admin` 목업 사용자. 빌드 결과물에서는 [관리자] 버튼이 보이지 않고 `/admin`은 권한 없음으로 표시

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
- 기존 파일 수정: `src/main.jsx`(/admin 분기), `src/aim-ui/components/shared.jsx`(헤더 [관리자] 버튼), `src/i18n/locales/ko.json`, `en.json`(`admin`, `header.admin` 키)

## 실행
```bash
npm ci
node --test tests/*.test.js
npm run dev   # http://localhost:5173/admin
```

## 다음 단계
- `src/admin/adminApiKeycloak.js` 작성 후 `adminApi.js` import 교체 (함수: `whoami`, `listUsers`, `getRealmRoles`, `addRealmRole`, `removeRealmRole`, `getUserGroups`, `addToGroup`, `removeFromGroup`, `setEnabled`)
- `src/auth/session.js`를 `aim-frontend` 로그인 정보로 교체. `aim-admin`만 접근
- Admin API는 `aim-backend` 경유 (서비스 계정 `view-users`, `manage-users`)
- 공개 입구에서 `/admin` 접근 제한 여부
- 가입·승인 알림 메일 (Gmail SMTP)
