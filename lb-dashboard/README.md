# AIM LB 관제 — 자동 복구 + 수동 Failback (로컬 검증판)

기존 읽기 전용 프로젝트의 별도 복사본입니다. 실제 NHN Cloud 제어는 **기본 비활성화**입니다.
코드의 가상 인프라 테스트는 완료했으나 NHN 실서버 제어는 아직 검증하지 않았습니다.

## 1. NHN Cloud 사전 준비 (관리자 승인)
- NHN Cloud 콘솔: 유저 메뉴 > 역할 및 관리 > API 보안 설정 > User Access Key 생성.
- 토큰 형식: 기본. 별도 IAM 계정/최소 권한 권장. 기존 팀원의 키를 임의 사용하지 않습니다.
- Compute Instance의 서비스 Appkey 확인(URL & Appkey 화면), 실제 리전 확인(KR1/KR2/KR3/JP1 중 실제 값).
- Instance Appkey와 Tenant ID는 서로 다른 값입니다.
- 아래 명령을 A/B VM 각각에서 실행해 UUID를 확인합니다(메타데이터 접근 가능할 경우).
  curl -fsS --max-time 5 http://169.254.169.254/openstack/latest/meta_data.json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("name"),d.get("uuid"))'
- NHN 자격 증명/제어 키를 코드, JSON, HTML, Git, 채팅에 남기지 않습니다.
- API가 필요로 하는 권한은 정확히 해당 VM 조회 및 A의 중지/기동입니다. 계정 수준 제약은 클라우드 IAM 에서 별도 적용해야 합니다.

## 2. Windows PC 로컬 환경변수
기존 Uvicorn(8081)을 Ctrl+C로 정지하되 SSH 터널(19090)은 유지합니다.
새 ZIP을 별도 폴더에 압축 해제하고 main.py가 있는 폴더에서 PowerShell 실행:

    python -m pip install -r requirements.txt
    $env:PROMETHEUS_URL = "http://127.0.0.1:19090"
    $env:NHN_USER_ACCESS_KEY = (New-Object System.Net.NetworkCredential("", (Read-Host "User Access Key ID" -AsSecureString))).Password
    $env:NHN_SECRET_ACCESS_KEY = (New-Object System.Net.NetworkCredential("", (Read-Host "Secret Access Key" -AsSecureString))).Password
    $env:NHN_INSTANCE_APPKEY = (New-Object System.Net.NetworkCredential("", (Read-Host "Instance Appkey" -AsSecureString))).Password
    $env:NHN_REGION = Read-Host "실제 지역 코드 (KR1/KR2/KR3/JP1)"
    $env:NHN_LB_A_ID = Read-Host "server-lb UUID"
    $env:NHN_LB_B_ID = Read-Host "server-lb-b UUID"
    $env:LB_SSH_KEY = "C:\Users\92\Downloads\goodee-mlops.pem"
    $env:LB_SSH_USER = "rocky"
    $env:AIM_ALLOW_CONTROL = "0"

SSH는 Windows OpenSSH, VPN, 기존에 검증한 known_hosts가 필요합니다. 두 LB에 정상 SSH 접속을 먼저 확인하세요. 프로그램은 호스트 키 검증을 우회하지 않습니다. A/B의 nginx/keepalived가 active 및 enabled여야 합니다. B의 rocky 계정은 고정된 systemctl 및 systemd-run 명령을 sudo -n으로 실행할 수 있어야 합니다. 임의의 명령을 프론트에서 입력할 수 있는 API는 없습니다.

## 3. 읽기 전용 사전 점검 (VM 상태 변경 없음)

    python preflight.py

Compute token 발급, 카탈로그, 정확한 A/B ID/이름/IP, cloud ACTIVE, SSH 및 서비스 상태, VIP 일치, B sudo 허용 여부를 확인합니다. 실패하면 실제 장애 버튼을 실행하지 않습니다.

## 4. 관제 페이지 실행 / 실제 제어 승인
팀원과 장애 시간 및 비상 복구 담당을 합의합니다. NHN 콘솔을 비상 복구용으로 접근 가능한 상태로 유지합니다.
먼저 제어 비활성화로 실행 가능:

    python -m uvicorn main:app --host 127.0.0.1 --port 8081

제어를 승인할 때에만 Ctrl+C 후 같은 PowerShell에서 아래 설정. 승인 키는 NHN 접근 키와 별개로 최소 12자 이상의 새로운 임의 값으로 정하고 기억합니다.

    $env:AIM_CONTROL_KEY = (New-Object System.Net.NetworkCredential("", (Read-Host "새 로컬 제어 승인 키 (12자 이상)" -AsSecureString))).Password
    $env:AIM_ALLOW_CONTROL = "1"
    python -m uvicorn main:app --host 127.0.0.1 --port 8081

http://127.0.0.1:8081/lb 에 접속. 버튼 클릭 시 실제 조작 확인 및 별도의 로컬 제어 승인 키가 필요합니다.
A Active, B Standby, 두 Exporter/TCP 및 서비스 Probe 정상일 때만 장애 생성 가능.
A Standby, B Active 및 두 LB/서비스 정상일 때만 수동 Failback 가능.
다른 시나리오의 실제 제어는 미연동. RPS/개별 파드 상태/정확한 failover 시간은 미수집.

## 5. 동작 및 복구
- 장애 생성: 정확히 server-lb(A) ID만 os-stop(중지/SHUTOFF); 삭제/종료(shelve)하지 않습니다.
- A SHUTOFF, A Exporter down, B VIP/TCP 및 서비스 Probe 성공 확인 후 A os-start.
- A ACTIVE, A Standby/B Active, 양쪽 VM의 nginx/keepalived 및 서비스 상태 확인 후 수동 원복 버튼 활성화.
- 실패/timeout이면 A 재기동 상태 확인을 시도하고 오류 표시. 실제 서비스 복구가 확인되지 않으면 성공이라고 표시하지 않습니다.
- 수동 Failback: B에 45초 독립 복구 타이머를 먼저 설정하고 B Keepalived 정지 → A VIP 직접 확인 → B Keepalived 재시작 → Prometheus/SSH 실제 상태 확인.
- 로컬 Python 프로세스는 백그라운드 작업을 유지합니다. 테스트 도중 PC 종료, Uvicorn 종료, VPN 끊김, 토큰 만료, 클라우드 제어 권한 회수 등은 A의 자동 복구를 방해할 수 있습니다. 비상 시 A VM을 NHN 콘솔에서 시작하고 B Keepalived 실행 여부를 확인하세요. 독립적인 영속 제어 컨트롤러는 향후 통합 배포 단계에서 구현할 대상입니다.
- 시작 후 UI 단절/요청 결과 미확인 시 버튼을 연타하지 마세요. NHN 서버 상태와 관제 상태를 확인하세요.
- 이 로컬판은 127.0.0.1:8081 요청, 동일 Origin, 승인 키, 구체적인 대상 VM 및 상태 검증을 사용합니다. 공개 서비스 또는 Kubernetes에 그대로 제어 API를 노출하면 안 됩니다. 팀 배포 시 운영자 인증/인가, 네트워크 제한, Secret, 권한 관리, 감사 로그, 영속/독립 복구 제어를 별도로 구성해야 합니다.

## 6. 테스트

    python -m unittest discover -s tests -v

가상 인프라 테스트는 실제 NHN API / SSH를 호출하지 않습니다.

공식 문서:
- https://docs.nhncloud.com/ko/nhncloud/ko/public-api/user-access-key-token/
- https://docs.nhncloud.com/ko/Compute/Instance/ko/public-api/
