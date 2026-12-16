# 관리자 화면 (/admin) — 1단계: 화면만 (가짜 데이터)

외부 사용자 가입 승인 화면이다. Keycloak은 팀원이 배포 중이라, 지금은 **가짜 데이터로 화면과 동작만** 만든다. 데이터 함수 이름과 형식은 Keycloak Admin REST API에 맞췄다.

## 화면
- 탭: 승인 대기 / 승인된 사용자 / 거절·차단 (건수 표시), 검색, 새로고침
- 승인 대기: [승인] → `aim-viewer` 역할 부여, [거절] → 로그인 차단 (계정은 삭제하지 않음)
- 승인된 사용자: [역할 회수] → 승인 대기로, [차단]. `aim-admin` 계정은 버튼 없음
- 거절·차단: [다시 허용] → 승인 대기로
- 모든 작업은 확인 창을 거친다. 이메일 미인증 사용자는 표시하고 승인 시 경고
- 한국어·영어 (`admin.*` 키)

상태 판정: `enabled=false` → 거절·차단, `aim-viewer`/`aim-admin` 보유 → 승인됨, 그 외 → 승인 대기 (`src/utils/adminUsers.js`)

## 파일
| 파일 | 내용 |
|---|---|
| `src/aim-ui/pages/AdminPage.jsx` | 화면 (기존 `Header`·`Footer`, 표·배지 스타일 재사용) |
| `src/aim-ui/styles/admin.css` | 관리자 화면 전용 스타일 (`admin-` 접두어) |
| `src/hooks/useAdminUsers.js` | 목록 조회, 승인·거절·회수·다시 허용 |
| `src/admin/adminApi.js` | 데이터 계층 선택 (지금은 가짜) |
| `src/admin/adminApiMock.js` | 가짜 데이터 |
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
1. `src/admin/adminApiKeycloak.js`: `adminApiMock.js`와 같은 함수(`whoami`, `listUsers`, `getRealmRoles`, `addRealmRole`, `removeRealmRole`, `setEnabled`)를 Keycloak 호출로 구현 → `adminApi.js`의 import 한 줄 교체
2. 관리자 로그인: Keycloak 로그인, `aim-admin` 역할만 입장
3. Admin API 호출 경로: 브라우저 직접 호출(CORS·관리 권한 토큰이 브라우저에 있음) 대신 **백엔드 경유**를 권장. 결정 필요
4. 공개 입구에서 `/admin` 접근 제한 (관리 도구는 VPN 전용 원칙). 결정 필요
5. 가입·승인 알림 메일 (Gmail SMTP)
