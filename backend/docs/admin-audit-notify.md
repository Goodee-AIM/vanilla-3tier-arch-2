# 작업 기록 · 가입 알림

## 무엇이 추가되나
| 항목 | 내용 |
|---|---|
| 표 | `audit_logs` 1개 (`migrations/20261218_audit_logs.sql`). 기존 표 변경 없음 |
| 기록 | 승인·거절(성공/실패), 가입 신청(자동). 처리자, 시각(UTC), 대상, 역할, 출발지 IP |
| 조회 API | `GET /api/admin/audit-logs?limit=100` (aim-admin만) |
| 휴대폰 알림 | 새 가입자 → 관리자 휴대폰(ntfy), "승인 대기 N명"만 |
| 메일 | 관리자(Keycloak `approved-admins` 그룹 전원 + `ADMIN_NOTIFY_EMAILS`): 새 가입자(아이디·이름·이메일·신청 시각). 가입자: 승인·거절 결과. 문구는 `app/services/mail_templates.py`. 이메일은 메일 본문에만, DB 저장 안 함 |
| 나중 | 같은 표에 대시보드 사용자 활동(`actor_type=user`) 기록 가능 |

기록·알림이 실패해도 승인·거절은 그대로 진행된다(로그만 남김).

## 가입 알림 방식
| 방법 | 판단 |
|---|---|
| Keycloak realm SMTP | 인증 메일·비밀번호 찾기용. "새 가입자 → 관리자" 기능 없음 |
| Keycloak 이벤트 확장(Java) | 즉시 가능하지만 이미지 재빌드 필요 |
| **백엔드가 5분마다 승인 대기 목록 확인 (선택)** | 코드만 추가. 최대 5분 늦음. 알린 사람은 `audit_logs`에 남겨 중복 없음 |

처음 켜면 그때 대기 중인 사람 수를 한 번 알린다.

## 환경변수
| 이름 | 예 | 비고 |
|---|---|---|
| `NTFY_URL` | `http://ntfy.cnc-wearpoint.svc.cluster.local` | 클러스터 내부 주소 |
| `NTFY_TOPIC` | `aim-admin-alerts` | |
| `NTFY_TOKEN` | `tk_...` | Secret |
| `SIGNUP_CHECK_SECONDS` | `300` | 0이면 가입 알림 끔 |
| `AUDIT_VPN_SOURCE_IPS` | `10.10.1.77` | 이 IP면 화면에 "VPN" |
| `SMTP_USER` / `SMTP_PASSWORD` / `ADMIN_NOTIFY_EMAILS` | | 메일. Secret `aim-backend-mail`. SMTP 비우면 안 보냄. `ADMIN_NOTIFY_EMAILS`는 관리자 그룹 외 추가 수신자(비워도 됨) |
| `SIGNUP_RESULT_MAIL` | `1` | 0이면 가입자 승인·거절 메일만 끔 |

`NTFY_URL`·`NTFY_TOPIC`이 비면 알림만 건너뛰고 나머지는 기존과 같다.

## 표 만들기
앱이 자동으로 만들지 않는다. 배포 전에 한 번 수동 실행 (`CREATE TABLE IF NOT EXISTS`라 두 번 실행해도 안전).

## 적용 순서
1. 브랜치 `feature/admin-audit-log`에 패치 적용 → push → main 병합 → Jenkins 배포
2. `migrations/20261218_audit_logs.sql` 실행 (배포 전이나 직후. 표가 없으면 기록만 실패하고 승인·거절은 정상)
3. 프론트 aim-admin-1218b 배포(작업 기록 메뉴)
4. 확인: VPN에서 승인 또는 거절 1건 → 작업 기록에 처리자·대상·출발지 "VPN"
   - 출발지가 `10.10.1.52`(server-lb)로 보이면 server-lb가 `X-Forwarded-For`를 안 넘기는 것
5. 휴대폰 알림(ntfy)은 나중에 aim-vpn `docs/ntfy.md` 후 `NTFY_*` 추가. 그 전까지 알림 꺼짐

## 사용자 활동 기록 (1218d)
| 항목 | 내용 |
|---|---|
| 방식 | 미들웨어(`app/services/activity_log.py`). 요청은 막지 않고 응답 뒤 별도 스레드에서 기록 |
| 기록 | Set test 업로드·추론(추론 번호·파일 이름·크기), 재시도, 재생 추론, 알림 확인, 전체 재생 시작, IoT 데이터 초기화, 그 밖의 쓰기(로그인 사용자만, 경로만) |
| 제외 | 조회(GET), 프로그램용(minio-event, start/pause/reset, predict, prediction-auth, iot-batches 장치 요청·readiness·reset-command/ack), 로그인 토큰 없는 기타 쓰기, /api/admin(따로 기록), 구간 지정(그래프용 자동 계산) |
| 사용자 | 토큰이 유효하면 UUID만, 없거나 틀리면 익명. 이름·이메일 저장 안 함 |
| 결과 | 성공 / 거부(401·403·429) / 실패 |
| 보관 | 1년(`AUDIT_RETENTION_DAYS`, 기본 365, 0이면 삭제 안 함). 하루 한 번 삭제 |
| 표 | 기존 `audit_logs` 그대로(변경 없음) |
| 조회 | `GET /api/admin/audit-logs?actor_type=user` |
| 화면 표시 | 작업 기록 API가 응답할 때 Keycloak(aim-backend 서비스 계정)에 물어 UUID → 아이디. 5분 캐시, 실패·탈퇴는 UUID 앞 8자리 (1218e) |

## 회원 목록
| 항목 | 내용 |
|---|---|
| API | `GET /api/admin/users` (aim-admin만, 읽기만) |
| 출처 | Keycloak 그룹 `approved-admins`·`approved-users`·`pending-members` 멤버. 서비스 계정 제외 |
| 상태 | 관리자 / 일반 / 대기 / 거절됨(대기 그룹+비활성) / 사용 중지(승인 그룹+비활성) |
| 저장 | 없음. 화면을 열 때마다 Keycloak에서 조회 |
