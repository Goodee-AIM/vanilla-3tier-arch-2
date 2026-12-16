# 관리자 화면 (/admin) — 1단계: 화면만 (가짜 데이터)

외부 사용자 가입 승인 화면이다. Keycloak은 팀원이 배포 중이라, 지금은 **가짜 데이터로 화면과 동작만** 만든다. 데이터 함수 이름과 형식은 Keycloak Admin REST API에 맞췄다.

## Keycloak 기준 (담당자 확인, 2026-12-16)
- Realm `aim`, 로그인 Client `aim-frontend` (대시보드와 관리자 화면 공용, 관리자 전용 Client 없음), 백엔드 Client `aim-backend`
- 권한은 그룹이 아니라 **Realm Role**: 일반 사용자 `aim-user`, 관리자 `aim-admin` (관리자는 대시보드도 사용), 승인 대기 `aim-pending`
- 신규 가입자는 `pending-members` 그룹 + `aim-pending` 역할
- 승인 = **관리자가 고른 역할**(`aim-user` 또는 `aim-admin`) 부여 → `aim-pending` 제거 → `pending-members`에서 제거 (역할을 먼저 붙여 중간 실패 시 "아무 표시 없음" 상태를 피함)
- 설정 값: `src/admin/keycloakConfig.js`, 역할·그룹 이름: `src/utils/adminUsers.js`

## 화면
- 탭: 승인 대기 / 승인된 사용자 / 거절·차단 (건수 표시), 검색, 새로고침. 역할·그룹 열 표시
- 승인 대기: [승인] → 확인 창에서 역할 선택(기본 `aim-user`) → 역할 부여 + 대기 표시(`aim-pending`, `pending-members`) 제거. [거절] → 로그인 차단
- 승인된 사용자: [역할 회수] → `aim-pending`·`pending-members` 다시 부여 + 승인 역할 제거 (승인 대기로). [차단]. `aim-admin` 계정은 버튼 없음 (관리자 잠김 방지)
- 거절·차단: [다시 허용] → 로그인 허용. 역할·그룹을 건드리지 않았으므로 이전 상태로 돌아감
- 이메일 미인증 사용자 표시·경고, `aim-admin` 선택 시 경고
- `aim-pending`도 `pending-members`도 승인 역할도 없는 계정(관리자가 직접 만든 계정 등)은 승인 대기 탭에 "대기 표시 없음"으로 표시

상태 판정: `enabled=false` → 거절·차단, `aim-user`/`aim-admin` 보유 → 승인됨, 그 외 → 승인 대기. Keycloak 기본 역할(`default-roles-aim` 등)은 무시

**추측(담당자 확인 필요):** 역할 회수 시 `aim-pending`·`pending-members`를 다시 붙이는 것, 거절을 "삭제" 대신 "로그인 차단(enabled=false)"으로 하는 것

## 파일
| 파일 | 내용 |
|---|---|
| `src/aim-ui/pages/AdminPage.jsx` | 화면 (기존 `Header`·`Footer`, 표·배지 스타일 재사용) |
| `src/aim-ui/styles/admin.css` | 관리자 화면 전용 스타일 (`admin-` 접두어) |
| `src/hooks/useAdminUsers.js` | 목록 조회, 승인·거절·회수·다시 허용 |
| `src/admin/adminApi.js` | 데이터 계층 선택 (지금은 가짜) |
| `src/admin/adminApiMock.js` | 가짜 데이터 (역할·그룹 포함) |
| `src/admin/keycloakConfig.js` | realm, Client ID (비밀 값 없음) |
| `src/utils/adminUsers.js`, `src/utils/adminRoute.js` | 상태 판정, `/admin` 경로 판정 |
| `tests/adminUsers.test.js` | 위 두 파일 테스트 |

기존 파일 변경: `src/main.jsx` (`/admin`이면 관리자 화면, `lazy`로 불러와 다른 화면 번들에 섞이지 않음), `src/i18n/locales/ko.json`·`en.json` (`admin` 키 추가). 그 외 기존 화면·경로는 그대로다.

## 확인
```bash
npm ci
node --test tests/*.test.js   # 기존 + 관리자 테스트
npm run dev                   # http://localhost:5173/admin
```

## 다음 단계 (Keycloak 배포 후)
1. `src/admin/adminApiKeycloak.js`: `adminApiMock.js`와 같은 함수(`whoami`, `listUsers`, `getRealmRoles`, `addRealmRole`, `removeRealmRole`, `getUserGroups`, `addToGroup`, `removeFromGroup`, `setEnabled`)를 Keycloak 호출로 구현 → `adminApi.js`의 import 한 줄 교체
2. 관리자 로그인: `aim-frontend`로 Keycloak 로그인, `aim-admin` 역할만 입장
3. Admin API 호출 경로: 브라우저 직접 호출(관리 권한 토큰이 브라우저에 있음) 대신 **`aim-backend` 경유**를 권장 (서비스 계정에 `realm-management`의 `view-users`·`manage-users` 필요). 백엔드는 요청자 토큰의 `aim-admin`을 확인한 뒤 호출. 결정 필요
4. 공개 입구에서 `/admin` 접근 제한 (관리 도구는 VPN 전용 원칙). 결정 필요
5. 가입·승인 알림 메일 (Gmail SMTP)
