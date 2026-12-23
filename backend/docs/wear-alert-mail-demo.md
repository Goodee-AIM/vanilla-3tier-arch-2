# 공구 마모 가상 메일 시연

공정 모니터링이 저장한 새 경고·위험 알림을 Mailpit 가상 수신함에서 확인합니다. 메일에는 Set, 단계, 기존 판정 메시지, 마모량과 발생 시각이 표시됩니다.

## 배포

1. MySQL 관리자 세션에서 `backend/sql/cnc/migrations/20261223_wear_alert_mail.sql`을 한 번 실행합니다. 이 시점까지 쌓인 이력은 발송 대상에서 제외됩니다. 운영 백엔드 계정에는 새 체크포인트 테이블의 SELECT 및 UPDATE 권한이 필요합니다.
2. `backend/infra/wear-alert-mailpit.yaml`을 운영 배포 저장소에 반영합니다. 직접 관리하는 시연 환경에서는 저장소 루트에서 다음 명령을 사용할 수 있습니다.

   ```bash
   kubectl apply -f backend/infra/wear-alert-mailpit.yaml
   kubectl -n cnc-wearpoint rollout status deployment/wear-alert-mailpit
   ```

3. 새 코드를 포함한 백엔드 이미지를 빌드하고, 운영 백엔드 Deployment의 환경 변수에 다음 값을 추가한 뒤 배포합니다.

   ```yaml
   - name: WEAR_ALERT_MAIL_HOST
     value: wear-alert-mailpit
   ```

4. 발표 PC에서 클러스터에 접속할 수 있는 터미널로 다음 명령을 실행한 뒤 브라우저에서 `http://127.0.0.1:8025`를 엽니다. 서버에서 명령을 실행한다면 그 서버의 8025 포트를 발표 PC 쪽으로 SSH 전달합니다.

   ```bash
   kubectl -n cnc-wearpoint port-forward svc/wear-alert-mailpit 8025:8025
   ```

5. CNC에 새 경고·위험 알림이 기록된 뒤 가상 수신함의 제목과 시각을 확인합니다. 수신 주소는 `operator@example.test`입니다.

## 동작

SMTP 주소가 비어 있으면 발송 작업이 시작되지 않습니다. 여러 백엔드 파드가 있는 경우에도 하나만 동시에 발송합니다. SMTP 발송이 실패한 알림은 다음 순회에서 재시도합니다. SMTP가 메일을 수락한 직후 DB 기록이 실패하면 같은 메일이 다시 수신될 수 있습니다. 시연용 Mailpit은 파드 재생성 시 받은 메일이 초기화됩니다.
