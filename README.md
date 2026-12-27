# AIM · AI 기반 CNC 공구 마모 진단 서비스

공장에서 금속을 깎는 공구는 닳을수록 제품 치수가 틀어지지만, 언제 바꿔야 할지는 눈으로 판단하는 경우가 많습니다.
AIM은 **공구 사진과 절삭 센서 데이터를 AI로 분석해 마모량을 예측하고, 교체할 때를 알려주는 웹 서비스**입니다.

**서비스** [aimw.duckdns.org](https://aimw.duckdns.org) (가입 후 관리자 승인 필요) · **배포 저장소** [aim-deploy](https://github.com/Goodee-AIM/aim-deploy)

![센서 분석이 끝나 정상 판정이 나온 뒤, 다른 공구의 위험 알림을 눌러 확인하는 화면](docs/images/monitoring-demo.gif)
<sub>시연 환경에서 촬영했습니다. 분석이 끝나면 마모량과 상태가 표시되고, 위험한 공구가 생기면 알림이 뜹니다.</sub>

## 한눈에 보기

| 무엇을 | 결과 | 자세히 |
|---|---|---|
| **사진과 센서를 함께 보는 AI 모델** | 시험 데이터 396건에서 마모량 평균 오차 25.0µm, 마모 유형 정확도 94.2% | [검증 보고서](backend/docs/model-lifecycle/MODEL_LIFECYCLE_VERIFICATION_REPORT.md) |
| **빨라진 추론** | 추론 코드를 고쳐 평균 약 5.2초에서 약 1.1초로 단축 | [검증 보고서](backend/docs/model-lifecycle/MODEL_LIFECYCLE_VERIFICATION_REPORT.md) |
| **코드 품질을 통과해야 배포** | 프론트엔드 테스트와 SonarQube 기준을 통과하면 바뀐 부분만 빌드해 배포 | [`Jenkinsfile`](Jenkinsfile) |
| **승인과 기록이 남는 회원 관리** | 관리자 승인 후 이용, 승인·업로드·알림 확인 내역을 작업 기록으로 보관 | [`auth.py`](backend/app/core/auth.py) · [`audit_log.py`](backend/app/services/audit_log.py) |
| **장애를 직접 내고 복구를 확인** | 서버·DNS·AI 모델 등 5가지 장애의 감지와 복구 과정을 한 화면에서 확인 | [장애 대응](#장애를-내고-복구를-확인합니다) |

모델 정확도는 2026-11-21, 추론 시간은 2026-11-20에 PyTorch 모델로 측정했습니다. 이후 추론 엔진을 ONNX Runtime으로 바꿨습니다.

## 기술 스택

| 분야 | 기술 |
|---|---|
| **웹 서비스** | ![React](https://img.shields.io/badge/React-2B3648?style=flat-square&logo=react&logoColor=61DAFB) ![Vite](https://img.shields.io/badge/Vite-2B3648?style=flat-square&logo=vite&logoColor=BD8CFF) ![Nginx](https://img.shields.io/badge/Nginx-2B3648?style=flat-square&logo=nginx&logoColor=22C55E) ![Python](https://img.shields.io/badge/Python-2B3648?style=flat-square&logo=python&logoColor=5AA3E0) ![FastAPI](https://img.shields.io/badge/FastAPI-2B3648?style=flat-square&logo=fastapi&logoColor=2DD4BF) |
| **AI 모델** | ![PyTorch](https://img.shields.io/badge/PyTorch-2B3648?style=flat-square&logo=pytorch&logoColor=FF6B4A) ![ONNX Runtime](https://img.shields.io/badge/ONNX_Runtime-2B3648?style=flat-square&logo=onnx&logoColor=60A5FA) ![MLflow](https://img.shields.io/badge/MLflow-2B3648?style=flat-square&logo=mlflow&logoColor=38BDF8) |
| **데이터 저장** | ![MySQL](https://img.shields.io/badge/MySQL-2B3648?style=flat-square&logo=mysql&logoColor=6FB1DC) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-2B3648?style=flat-square&logo=postgresql&logoColor=7C9CF5) ![MinIO](https://img.shields.io/badge/MinIO-2B3648?style=flat-square&logo=minio&logoColor=F0637C) |
| **배포 자동화** | ![Gitea](https://img.shields.io/badge/Gitea-2B3648?style=flat-square&logo=gitea&logoColor=86C440) ![Jenkins](https://img.shields.io/badge/Jenkins-2B3648?style=flat-square&logo=jenkins&logoColor=F0706A) ![SonarQube](https://img.shields.io/badge/SonarQube-2B3648?style=flat-square&logo=sonarqubeserver&logoColor=5AA9F5) ![Buildah](https://img.shields.io/badge/Buildah-2B3648?style=flat-square) ![Zot](https://img.shields.io/badge/Zot-2B3648?style=flat-square) ![Argo CD](https://img.shields.io/badge/Argo_CD-2B3648?style=flat-square&logo=argo&logoColor=FF9466) |
| **인프라** | ![NHN Cloud](https://img.shields.io/badge/NHN_Cloud-2B3648?style=flat-square) ![Kubernetes](https://img.shields.io/badge/Kubernetes-2B3648?style=flat-square&logo=kubernetes&logoColor=6B9BFF) ![CRI-O](https://img.shields.io/badge/CRI--O-2B3648?style=flat-square) ![Podman](https://img.shields.io/badge/Podman-2B3648?style=flat-square&logo=podman&logoColor=C77DDB) |
| **네트워크 · 인증** | ![Envoy Gateway](https://img.shields.io/badge/Envoy_Gateway-2B3648?style=flat-square&logo=envoyproxy&logoColor=D48AC2) ![Cilium](https://img.shields.io/badge/Cilium-2B3648?style=flat-square&logo=cilium&logoColor=F8C517) ![WireGuard](https://img.shields.io/badge/WireGuard-2B3648?style=flat-square&logo=wireguard&logoColor=F0666A) ![BIND](https://img.shields.io/badge/BIND-2B3648?style=flat-square) ![Keycloak](https://img.shields.io/badge/Keycloak-2B3648?style=flat-square&logo=keycloak&logoColor=E5E7EB) |
| **모니터링** | ![Prometheus](https://img.shields.io/badge/Prometheus-2B3648?style=flat-square&logo=prometheus&logoColor=FF7A4D) ![Grafana](https://img.shields.io/badge/Grafana-2B3648?style=flat-square&logo=grafana&logoColor=FF9640) ![Alertmanager](https://img.shields.io/badge/Alertmanager-2B3648?style=flat-square) |

## 데이터가 진단이 되기까지

```mermaid
flowchart LR
    iot["IoT Gateway<br/>사진 · 센서 수집"] --> minio[("MinIO<br/>파일 저장")]
    user["사용자 업로드"] --> api
    minio --> api["Backend<br/>FastAPI"]
    api <--> serving["Model Serving<br/>ONNX Runtime"]
    mlflow["MLflow<br/>모델 버전 관리"] --> serving
    api <--> db[("MySQL<br/>결과 · 알림 · 기록")]
    api --> web["대시보드<br/>React"]

    style serving fill:#dbeafe,stroke:#2563eb,color:#0f172a
```

예측한 마모량에 따라 세 단계로 알려줍니다.

| 상태 | 예측 마모량 |
|---|---|
| 정상 | 150µm 미만 |
| 경고 | 150µm 이상 200µm 미만 |
| 위험 | 200µm 이상 |

## AI 모델

![ResNet-18로 사진을, 1D-CNN으로 센서를 분석한 뒤 합쳐 마모량과 마모 유형을 예측하는 구조](ai/assets/model_architecture.png)

사진은 ResNet-18, 센서 신호는 1D-CNN으로 각각 분석한 뒤 결과를 합쳐 **마모량과 마모 유형을 한 번에 예측**합니다.
학습과 시험 데이터는 공구 세트 단위로 나눠, 시험에 쓴 공구가 학습에 섞이지 않게 했습니다.

- 데이터: 밀링 공구 마모 공개 데이터셋 [MATWI](https://iiw.kuleuven.be/onderzoek/eavise/MATWI/MATWI)
- 유형 정확도 94.2%는 모두 가장 많은 유형으로 답했을 때의 70.7%와 비교해 볼 수 있습니다.
- 전처리와 학습 방법은 [`ai/README.md`](ai/README.md)에 있습니다.

## 서비스를 만들며 신경 쓴 점

- **사진은 한 번만 계산합니다.** 모델을 사진 부분과 센서 부분으로 나눠, 센서 구간이 여러 개여도 사진 분석을 반복하지 않습니다. ([`onnx_inference.py`](backend/ml/serving/onnx_inference.py))
- **자동 분석 때문에 사용자 요청이 밀리지 않습니다.** 자동 모니터링과 사용자 업로드가 추론 자리를 따로 씁니다. ([`inference_capacity.py`](backend/app/services/inference_capacity.py))
- **서버가 2대여도 자동 분석이 겹치지 않습니다.** DB 잠금을 잡은 서버만 추론을 보냅니다. ([`iot_inference_worker.py`](backend/app/services/iot_inference_worker.py))
- **늦게 도착한 결과는 버립니다.** 재생 회차와 측정 번호가 모두 맞는 결과만 화면에 반영합니다. ([`monitoring_inference_queue.py`](backend/app/services/monitoring_inference_queue.py))
- **작업 기록에 이름과 이메일을 저장하지 않습니다.** 처리한 사람은 고유 번호로만 남기고, 관리자가 볼 때 아이디로 바꿔 보여 줍니다. ([`activity_log.py`](backend/app/services/activity_log.py))

## 회원 승인과 작업 기록

가입한 사람은 관리자가 승인한 뒤에 대시보드를 쓸 수 있습니다. 로그인은 Keycloak이 맡고, 백엔드는 관리자 기능을 요청할 때마다 토큰의 서명과 권한을 확인합니다.

![누가 언제 무엇을 했는지 보여 주는 관리자 작업 기록 화면](docs/images/audit-log.png)
<sub>시연용 가상 계정으로 촬영했습니다.</sub>

## 장애를 내고 복구를 확인합니다

관제 화면에서 장애를 고르면 감지, 영향, 전환, 복구 과정이 단계별로 표시됩니다.

| 장애 | 복구 방식 | 코드 |
|---|---|---|
| IoT 게이트웨이 VM 정지 | 복구 컨트롤러가 VM을 다시 켜고, 새 데이터의 추론까지 확인 | [`iot-recovery-controller/`](iot-recovery-controller) |
| Primary 로드밸런서 정지 | 예비 로드밸런서가 접속을 이어받음 | [`lb-dashboard/`](lb-dashboard) |
| Primary DNS 응답 중단 | 예비 DNS가 대신 응답 | [`dns_state.py`](backend/app/api/routers/dns_state.py) |
| Compute Node 장애 | 다른 노드의 Pod가 처리하고, Kubernetes가 새 Pod를 배치 | [`node.html`](frontend/node.html) |
| 성능이 나쁜 모델 배포 | 품질 저하를 감지해 이전 모델로 자동 롤백 | [aim-deploy](https://github.com/Goodee-AIM/aim-deploy) |

![DNS 이중화 관제 화면. 주 DNS와 예비 DNS의 응답 상태를 보여 준다](docs/images/dns-failover.png)

## 코드가 배포되기까지

```mermaid
flowchart LR
    push["코드 Push"] --> detect["바뀐 부분 찾기"]
    detect --> test["자동 테스트"]
    test --> sonar{"SonarQube<br/>품질 기준"}
    sonar -- "통과" --> build["바뀐 이미지만 빌드"]
    sonar -- "미달" --> stop["배포 중단"]
    build --> repo["aim-deploy에<br/>새 버전 커밋"]
    repo --> argo["Argo CD가<br/>Kubernetes에 반영"]

    style stop fill:#fee2e2,stroke:#dc2626,color:#0f172a
```

<details>
<summary><b>전체 인프라 구성도 보기</b></summary>

![AIM 전체 구성도. 네트워크, Kubernetes 노드, IoT, CI/CD, MLOps](docs/images/architecture.png)

</details>

## 저장소 구조

```text
vanilla-3tier-arch-2
├── frontend/                  React 대시보드, 관리자 화면, 장애 관제 화면
├── backend/                   FastAPI 서버, 추론 작업, 알림, 회원 관리
│   └── ml/serving/            ONNX 추론 서버
├── ai/                        데이터 전처리와 모델 학습
├── mlflow/                    모델 등록과 버전 관리
├── keycloak/                  로그인·가입 화면 테마
├── database/                  MySQL 스키마
├── iot-recovery-controller/   IoT 게이트웨이 자동 복구
├── lb-dashboard/              로드밸런서 이중화 관제
├── docs/                      로컬 실행 방법, 데이터 등록 안내
└── Jenkinsfile                테스트, 품질 검사, 이미지 빌드
```

## 실행해 보기

프론트엔드 테스트와 빌드는 Node.js만 있으면 됩니다.

```bash
git clone https://github.com/Goodee-AIM/vanilla-3tier-arch-2.git
cd vanilla-3tier-arch-2/frontend
npm ci
node --test tests/*.test.js
npm run build
```

전체 서비스는 Podman Compose로 실행합니다. 환경 변수와 인증서 설정은 [로컬 실행 안내](docs/local-deployment.md) 2번부터 따라 하면 됩니다. 추론 서버는 MLflow에 모델이 등록되어 있어야 시작됩니다.

| 더 읽을 문서 | 내용 |
|---|---|
| [프론트엔드](frontend/README.md) | 화면 구성과 실행 방법 |
| [활동 기록 흐름](backend/docs/activity-log-flow.md) | 로그인부터 작업 기록이 남기까지 |
| [데이터셋 등록](docs/dataset-registration.md) | 측정 데이터를 자동으로 등록하는 규칙 |
| [백엔드(1차 프로젝트)](backend/README.md) | Kubernetes로 옮기기 전 구조와 API |

## 남은 과제

- **백엔드 테스트 정비**: 기능이 바뀐 뒤 함께 고치지 못한 테스트가 있어, 지금은 실패해도 배포를 막지 않고 경고로 표시합니다.
- **ONNX 전환 후 재평가**: 같은 시험 데이터 396건으로 정확도와 추론 시간을 다시 재야 합니다.
- **다양한 가공 조건**: 공개 데이터셋으로 만든 모델이라, 실제 현장 데이터로 검증이 필요합니다.

## 팀

| 이름 | 담당 |
|---|---|
| 구민석 (팀장) | Kubernetes 구축, 배포 자동화 |
| 강지인 | 인증 및 접근 제어, 모델 검증과 롤백 |
| 김정훈 | 인프라 모니터링, 배포 자동화 |
| 신상석 | 네트워크 보안, 서비스 도메인 관리 |
| 오성일 | 부하 분산 구축, 코드 품질 검증 |
