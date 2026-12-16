# 관리자 화면 (/admin)

외부 사용자 가입 승인 화면. 현재 목업 데이터로 동작하고, Keycloak 연동은 다음 단계.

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
- `src/aim-ui/pages/AdminPage.jsx`, `src/aim-ui/styles/admin.css`
- `src/hooks/useAdminUsers.js`
- `src/admin/adminApi.js`, `adminApiMock.js`, `keycloakConfig.js`
- `src/utils/adminUsers.js`, `src/utils/adminRoute.js`
- `tests/adminUsers.test.js`
- 기존 파일 수정: `src/main.jsx`(/admin 분기), `src/i18n/locales/ko.json`, `en.json`(`admin` 키)

## 실행
```bash
npm ci
node --test tests/*.test.js
npm run dev   # http://localhost:5173/admin
```

## 다음 단계
- `src/admin/adminApiKeycloak.js` 작성 후 `adminApi.js` import 교체 (함수: `whoami`, `listUsers`, `getRealmRoles`, `addRealmRole`, `removeRealmRole`, `getUserGroups`, `addToGroup`, `removeFromGroup`, `setEnabled`)
- `aim-frontend` 로그인, `aim-admin`만 접근
- Admin API는 `aim-backend` 경유 (서비스 계정 `view-users`, `manage-users`)
- 공개 입구에서 `/admin` 접근 제한 여부
- 가입·승인 알림 메일 (Gmail SMTP)
