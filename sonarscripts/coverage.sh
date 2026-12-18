#!/bin/bash
set -euo pipefail

# 테스트 결과 저장 디렉터리
reports="$PWD/.sonar-ci-reports"
mkdir -p "$reports"

git rev-parse HEAD | tee "$reports/source-revision.txt"

# 임시 테스트 환경 생성 및 종료 시 정리
work=$(mktemp -d /home/jenkins-agent/sonar-diagnostic.XXXXXX)
trap 'rm -rf -- "$work"' EXIT

# 현재 커밋의 Frontend, Backend 소스만 복사
git archive HEAD frontend backend | tar -x -C "$work"

mkdir -p "$work/frontend/coverage"

# Python Coverage 설정
cat > "$work/.sonar-coveragerc" <<'COV'
[run]
source = backend/app
relative_files = True
branch = True
COV

# 기존 컨테이너 이미지 사용
node_image=docker.io/library/node:26.13.0-alpine3.24
python_image=docker.io/library/python:3.12-slim-bookworm

# Frontend 의존성 설치
echo "=== Install Frontend Dependencies ==="

podman run --rm --pull=never \
    -v "$work:/work:Z" \
    -w /work/frontend \
    "$node_image" \
    npm ci --ignore-scripts --no-audit --no-fund

# Backend 의존성 설치
echo "=== Install Backend Dependencies ==="

podman run --rm --pull=never \
    -v "$work:/work:Z" \
    -w /work \
    "$python_image" \
    sh -c '
        python -m venv /work/.coverage-venv &&
        /work/.coverage-venv/bin/pip install \
            --no-cache-dir \
            -r backend/requirements.txt \
            "pytest==9.2.0" \
            "httpx2==2.16.0" \
            "pytest-cov==7.1.0"
    '

# Frontend 테스트 및 Coverage 생성
echo "=== Frontend Tests ==="

set +e

podman run --rm --pull=never --network=none \
    -v "$work:/work:Z" \
    -w /work \
    "$node_image" \
    sh -c '
        node --test \
            --experimental-test-coverage \
            --test-concurrency=2 \
            --test-reporter=spec \
            --test-reporter=lcov \
            --test-reporter-destination=stdout \
            --test-reporter-destination=frontend/coverage/lcov.info \
            frontend/tests/*.test.js
    ' 2>&1 | tee "$reports/frontend-test.log"

frontend_pipe=("${PIPESTATUS[@]}")
set -e

frontend_status=${frontend_pipe[0]}
test "${frontend_pipe[1]}" -eq 0

# Backend 테스트 및 Coverage 생성
echo "=== Backend Tests ==="

set +e

podman run --rm --pull=never --network=none \
    -v "$work:/work:Z" \
    -w /work \
    -e PYTHONPATH=/work/backend \
    "$python_image" \
    /work/.coverage-venv/bin/python -m pytest \
        backend/tests \
        --cov \
        --cov-config=/work/.sonar-coveragerc \
        --cov-report=term \
        --cov-report=xml:backend/coverage.xml \
        --junitxml=backend/test-results.xml \
    2>&1 | tee "$reports/backend-test.log"

backend_pipe=("${PIPESTATUS[@]}")
set -e

backend_status=${backend_pipe[0]}
test "${backend_pipe[1]}" -eq 0

# 테스트 종료 코드 저장
printf '%s %s\n' "$frontend_status" "$backend_status" \
    > "$reports/coverage-test-status.txt"

echo "Frontend test exit code: $frontend_status"
echo "Backend test exit code: $backend_status"

# Coverage 및 테스트 보고서 검증
test -s "$work/frontend/coverage/lcov.info"
test -s "$work/backend/coverage.xml"
test -s "$work/backend/test-results.xml"

# Jenkins와 SonarQube에서 사용할 보고서 복사
cp "$work/frontend/coverage/lcov.info" "$reports/lcov.info"
cp "$work/backend/coverage.xml" "$reports/coverage.xml"
cp "$work/backend/test-results.xml" "$reports/backend-test-results.xml"

echo "=== Generated Reports ==="
ls -lh "$reports"