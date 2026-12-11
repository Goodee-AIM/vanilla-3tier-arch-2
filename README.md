# CNC WearPoint

공구 이미지와 센서 CSV를 이용해 공구 마모량과 마모 유형을 예측하는 팀 프로젝트입니다.

이 문서는 2026-12-11 기준으로 확인된 공통 배포 환경을 설명합니다.
팀원 개인 환경과 kubeadm 검증 환경의 설정은 공통 환경과 구분해서 관리합니다.

## 1. 저장소

| 저장소 | 역할 |
|---|---|
| vanilla-3tier-arch | Frontend, Backend, AI Serving, DB 초기화 파일, MLflow, Jenkinsfile |
| aim-deploy | Kubernetes 배포 YAML과 배포 이미지 태그 |
| aim-monitoring | Prometheus·Grafana 설치 설정, 대시보드, 경고 규칙, 프록시 설정 |

공통 소스 저장소:

```bash
git clone http://git-aim.lab.terminal-lab.kr/aimgitea/vanilla-3tier-arch.git
cd vanilla-3tier-arch
```

배포 및 모니터링 저장소:

- http://git-aim.lab.terminal-lab.kr/aimgitea/aim-deploy
- http://git-aim.lab.terminal-lab.kr/aimgitea/aim-monitoring

비공개 저장소 접근에는 각자의 Gitea 계정과 저장소 권한이 필요합니다.
계정 비밀번호나 토큰을 Clone URL에 직접 넣지 않습니다.

## 2. 서비스 구성

| 구성요소 | 역할 |
|---|---|
| Frontend | 공구 이미지·센서 표시, Test Set 입력, 분석 결과·알림 화면 |
| Backend | 파일 처리, DB 연동, 추론 요청, 결과·알림 관리 |
| AI Serving | MLflow 모델 로딩, 이미지·센서 기반 추론 |
| MySQL | 측정 정보, 예측 결과, 알림 등 저장 |
| MLflow | 모델 등록·버전 관리 및 모델 파일 제공 |
| Prometheus | 애플리케이션·클러스터 지표 수집 및 보관 |
| Grafana | 추론 지표·서버 자원·경고 상태 시각화 |

Git Clone만으로 DB 데이터, 업로드 파일, 모델 아티팩트, Secret이 복원되지는 않습니다.
새 환경에는 해당 데이터를 별도로 준비해야 합니다.

## 3. 현재 공통 인프라

| VM | 역할 |
|---|---|
| Gitea VM | 소스·배포·모니터링 설정 저장 |
| Jenkins VM | Jenkins agent와 Buildah를 이용한 이미지 빌드·Push, k6 테스트 |
| Zot VM | 컨테이너 이미지 저장 |
| Argo VM | 별도 KIND 클러스터의 Argo CD로 dev 클러스터 배포 관리 |
| dev VM | KIND Kubernetes에서 앱·DB·MLflow·모니터링 실행 |

현재 앱은 Podman으로 직접 실행하는 방식이 아니라 Kubernetes에 배포됩니다.
dev의 KIND 노드 컨테이너를 실행하는 기반으로 Podman을 사용합니다.

### 서비스 접속

- 공통 웹: https://main.lab.terminal-lab.kr
- Jenkins: http://aim-jenkins.lab.terminal-lab.kr
- Grafana: https://aim-grafana.lab.terminal-lab.kr
- Zot: https://aim-registry.lab.terminal-lab.kr

웹의 외부 HTTPS 요청은 dev의 프록시 포트 8081을 거쳐
Kubernetes Frontend NodePort 30443으로 전달됩니다.
8081은 개발용 Frontend 실행 포트가 아니라 현재 공통 웹의 프록시 포트입니다.

Argo CD는 dev의 Kubernetes API에 인증된 연결로 접근합니다.
이 연결은 클러스터 관리용이며, Argo VM과 dev VM의 자원을 합치는 연결은 아닙니다.

## 4. CI/CD 흐름

1. 개발자가 Gitea에 코드 변경을 Push합니다.
2. 공통 Jenkins Multibranch 작업은 main만 빌드 대상으로 사용합니다.
3. Jenkinsfile이 변경 경로에 따라 빌드 대상을 선택합니다.
4. Buildah가 이미지를 빌드하고 Zot에 Push합니다.
5. Jenkins가 aim-deploy/main의 해당 이미지 태그를 변경해 Push합니다.
6. Argo CD가 Git과 dev 클러스터의 차이를 확인합니다.
7. 자동 동기화가 활성화돼 있으면 자동 적용하며, 비활성화 상태에서는 수동 Sync합니다.
8. Kubernetes가 새 이미지로 Pod를 교체합니다.

이미지가 Registry에 올라가는 것만으로 Argo 배포가 발생하지는 않습니다.
Argo가 추적하는 배포 YAML의 변경이 필요합니다.

### 변경 경로와 빌드 대상

| 변경 경로 | 빌드 대상 |
|---|---|
| frontend/ | Frontend |
| backend/ | Backend |
| backend/ml/serving/ | Serving 및 Backend |
| database/ | Database |
| mlflow/ | MLflow |

비교할 이전 성공 커밋이 없거나 FORCE_REBUILD를 선택한 경우에는
전체 이미지가 빌드될 수 있습니다.
문서 변경만 있어도 Jenkins 작업 자체는 실행될 수 있지만,
유효한 비교 기준이 있고 앱 경로 변경이 없다면 앱 빌드는 생략될 수 있습니다.

DB 이미지의 초기화 SQL 변경은 기존 DB에 자동 마이그레이션되지 않습니다.

## 5. 팀 개발 방식

1. 최신 main에서 개인 작업 브랜치를 생성합니다.
2. 담당 코드를 수정하고 개별 환경에서 검증합니다.
3. 개인 브랜치에 Push합니다.
4. main 대상으로 Pull Request를 생성합니다.
5. 변경 내용과 공통 배포 영향을 검토한 뒤 병합합니다.
6. Jenkins·Argo 배포 후 공통 웹에서 다시 검증합니다.

예시:

```bash
git switch main
git pull --ff-only origin main
git switch -c feature/my-task

# 필요한 파일만 선택해서 추가합니다.
git add path/to/changed-file
git commit -m "Describe the change"
git push -u origin feature/my-task
```

위 예시는 이 문서의 Gitea 주소로 새로 Clone해서 origin이 Gitea인 경우입니다.
GitHub와 Gitea를 함께 사용하는 기존 폴더에서는 먼저 git remote -v로 대상을 확인합니다.
Gitea 원격 이름이 gitea이면 git push gitea 등의 명령으로 명시합니다.

### 개인 Jenkins·배포 환경

개인 환경에서 Jenkinsfile을 수정했다면 main 병합 전에 다음을 검토합니다.

- Registry 이미지 주소와 실제 Push 대상
- Jenkins agent 이름과 Credentials ID
- 배포 저장소 주소와 대상 브랜치
- 이미지 태그 중복 여부
- 브랜치 실행 조건

개인 환경의 Registry·브랜치 설정을 공통 main에 그대로 병합하지 않습니다.
공통으로 필요한 로직과 개인 환경 설정을 구분합니다.

개인 배포 브랜치는 별도의 Argo Application이 추적하도록 구성할 수 있습니다.
두 Argo Application이 같은 클러스터의 동일 리소스를 동시에 관리하지 않도록 합니다.

## 6. 환경 변수와 데이터

현재 Kubernetes 배포는 Deployment·StatefulSet의 환경 변수와
Kubernetes Secret을 사용합니다.
개발 폴더의 .env를 변경해도 실행 중인 Pod에 자동 반영되지는 않습니다.

새 환경에는 다음을 준비해야 합니다.

- MySQL 사용자·비밀번호와 애플리케이션 Secret
- DB 스키마 및 필요한 데이터
- Backend 파일 저장소와 업로드 데이터
- MLflow DB·모델 아티팩트 및 모델 접근 설정
- TLS 인증서·접속 주소·Origin 설정
- PersistentVolume 및 StorageClass

Secret 변경 시 기존 Pod의 환경 변수가 자동 갱신되는 것은 아닙니다.
필요한 재배포와 실제 연결 검증을 함께 진행합니다.

.env, 비밀번호, 토큰, 개인키, 실제 Secret 매니페스트,
DB 백업 SQL과 개인 임시 파일은 소스에 올리지 않습니다.

MinIO는 외부 스토리지 연동을 검증 중이며,
공통 Backend의 저장소 전환과 데이터 이전이 완료됐다고 가정하지 않습니다.

## 7. 배포 확인과 복구

배포 후 다음을 확인합니다.

- Argo CD의 목표 커밋과 동기화·건강 상태
- Pod Ready 상태와 실제 이미지 태그
- 웹에서 이미지·CSV 업로드 및 Test Set 분석 결과
- Backend·Serving 로그와 모니터링 지표

```bash
kubectl -n default get pods

kubectl -n default get pods \
  -o custom-columns='NAME:.metadata.name,READY:.status.containerStatuses[*].ready,IMAGE:.spec.containers[*].image'
```

### 이미지 복구

1. 변경 전 이미지 태그와 배포 저장소 커밋을 기록합니다.
2. 문제 발생 시 aim-deploy의 배포 변경 내용을 확인합니다.
3. 복구할 변경만 git revert하거나, 필요한 이미지 태그를 명시적으로 수정합니다.
4. 배포 저장소에 Push하고 Argo로 동기화합니다.
5. 실제 기능을 다시 검증합니다.

배포 커밋 이후 다른 정상 변경이 추가됐다면 최신 이력을 확인한 뒤 복구합니다.
소스의 문제 변경도 별도로 수정하거나 되돌려 재배포 시 재발하지 않도록 합니다.

이미지 복구는 DB 스키마, 데이터, 외부 모델, 업로드 파일을 되돌리지 않습니다.
Argo 화면에서만 과거 버전을 적용하면 이후 Git 동기화로 다시 바뀔 수 있으므로
Git의 원하는 상태도 함께 맞춰야 합니다.

## 8. 모니터링

설치·대시보드·경고 설정 원본은 aim-monitoring 저장소에서 관리합니다.
이 저장소를 Clone하는 것만으로 설정이 자동 적용되지는 않습니다.

### 현재 대시보드

- 추론 요청 처리 성공
- 추론 요청 거절 건수
- 추론 서버 오류 건수
- AI 계산 시간
- 분석 처리 시간
- 지표 수집 연결 상태
- 누적 요청 추이와 최근 AI 계산 시간
- Serving CPU·메모리
- dev 디스크 여유 공간
- 운영 경고 현황

추론 요청 지표는 Serving의 /predictions에 도착한 요청 기준입니다.
Frontend·Backend에서 먼저 차단된 요청이나 Backend DB 오류는 포함하지 않습니다.
성공 응답은 공구 이미지의 적합성이나 예측 정확성을 보장하지 않습니다.

AI 계산 시간은 model.predict() 실행 시간이며,
분석 처리 시간은 Serving 요청 처리 시간입니다.
분석 처리 시간에 AI 계산 시간이 포함됩니다.
브라우저부터 Backend·DB까지 포함한 사용자 전체 대기 시간과는 다릅니다.

누적 요청 지표와 누적 평균은 Serving 프로세스 재시작 시 초기화됩니다.
Prometheus에 이미 저장된 과거 지표와는 별개입니다.

### 경고

- 정상 수집되는 Serving 대상이 2분간 없을 때
- 최근 5분 동안 Serving 서버 오류가 증가했을 때
- dev 디스크 여유가 15% 미만으로 5분간 지속될 때

현재 외부 알림 전송은 사용하지 않고 Grafana에서 상태를 확인합니다.
경고용 고정 설명 문구 자체가 현재 장애 발생을 의미하지는 않습니다.

새 클러스터에서는 StorageClass, 네임스페이스, 지표 라벨,
디스크 장치·마운트 경로, 프록시 접속 주소를 확인해야 합니다.
Git에 저장된 설정에는 Prometheus의 과거 시계열 데이터가 포함되지 않습니다.

## 9. k6 테스트

k6는 Jenkins VM에서 실행하며 테스트 스크립트와 샘플은
현재 /root/k6-tests에 별도로 준비돼 있습니다.
해당 파일이 이 저장소에 포함돼 있다고 가정하지 않습니다.

확인된 테스트 결과:

| 조건 | 결과 |
|---|---|
| 웹 HTML 요청 10건 | 모두 HTTP 200 |
| 분석 1건 | HTTP 201, 분석 완료·예측 결과 확인 |
| 분석 순차 2건 | 모두 성공 |
| 분석 순차 10건, 완료 후 15초 대기 | 모두 성공, 평균 HTTP 처리 시간 약 3.46초 |
| 분석 동시 2건 | 1건 성공, 1건 PREDICTION_BUSY 429 |
| 분석 동시 10건 | 1건 성공, 9건 실패. 실패 원인별 분류는 미완료 |

현재 확인된 제한:

- Backend에 분석 중 요청을 거절하는 동시 실행 제한이 있습니다.
- Frontend Nginx 설정에 동일 IP 기준 평균 분당 5건 제한과 burst 설정이 있습니다.
- 빠른 반복 요청의 429는 응답 본문과 로그로 발생 위치를 구분해야 합니다.

Jenkins VM에서 현재 준비된 순차 테스트 실행 예시:

```bash
k6 run --vus 1 --iterations 10 /root/k6-tests/inference-paced.js
```

분석 테스트는 업로드 파일과 DB 결과를 저장할 수 있습니다.
테스트 후 저장 공간을 확인합니다.
현재 k6 결과는 터미널에서 확인했으며,
Prometheus Remote Write 연동은 아직 구성하지 않았습니다.

## 10. 개별 로컬 실행

초기 Podman Compose 실행 안내는
[로컬 배포 안내](docs/local-deployment.md)에 보존했습니다.

해당 문서는 초기 로컬 환경 기준입니다.
현재 코드·모델·DB 설정에 그대로 적용되는지는 검증해야 하며,
기존 dev 공통 클러스터와 별개로 사용합니다.

## 11. 진행 중인 작업

- 팀원 환경의 kubeadm Kubernetes 구성 및 기존 앱 검증
- MinIO 접근 권한·앱 연동 및 데이터 이전 검증

Istio, SonarQube, OPA 정책 검사, k6 결과의 Prometheus 연동 등은
공통 환경 적용 완료가 확인되지 않은 계획·검토 항목입니다.
개인 브랜치의 진행 상태와 main에 반영된 상태를 구분합니다.
