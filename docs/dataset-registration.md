# Dataset labels.csv 자동 등록 패치

## 변경 파일
- `backend/app/api/routers/dataset_registration.py`

`main.py`에서 `dataset_registration_router`를 이미 include하고 있으므로 변경할 필요가 없습니다.

## 등록 규칙
- 통합 labels 파일 기본 Object Key: `labels/labels.csv`
- 이미지: `images/set{N}/original/{ImageName}`
- 센서: `sensors/set{N}/{SensorName}`
- labels.csv의 Set, ImageName, SensorName, ImageID, SensorID, wear, type 사용
- 한 Set의 모든 행을 검증한 뒤 DB 트랜잭션으로 등록
- 기존 Measurement는 중복 생성하지 않으며, 기존 wear_labels는 덮어쓰지 않음
- 기존 `/register` API는 하위 호환 유지

## 수동 실행 API
POST `/api/measurements/datasets/register-from-labels`
```json
{"set_number": 11, "labels_key": "labels/labels.csv"}
```

## MinIO Webhook
POST `/api/measurements/datasets/minio-event`
- 환경변수 `MINIO_WEBHOOK_TOKEN`을 Backend에 설정해야 함.
- MinIO webhook target은 `Authorization: Bearer <token>` 헤더를 전달하도록 설정.
- 이벤트는 `labels/labels.csv` 업로드를 대상으로 설정.
- Webhook은 통합 labels.csv에 있는 Set 4~11을 순회하며 각 Set을 등록.
- 파일 누락/CSV 검증 실패 시 해당 요청은 실패 처리하며 DB 쓰기 전 전체 Set 파일 검증.

## 중요
1. 이 패치는 코드 변경이며, 아직 MinIO webhook target 설정은 별도로 해야 자동 실행됩니다.
2. 운영 반영 전에 API가 사용하는 실제 DB에 `measurements.source_type` 컬럼이 존재하는지 확인하세요. 현재 실행 중 API가 이미 `source_type`을 INSERT하므로 기존 런타임 스키마에 존재한다는 전제입니다.
3. 이미지 오브젝트는 목록 존재 여부를 확인합니다. 이미지 디코딩 검증은 별도로 추가하지 않았습니다.
4. `ImageDate`/`SensorDate`는 현재 API의 정합성에 영향이 없도록 이번 단계에서는 저장하지 않습니다.
