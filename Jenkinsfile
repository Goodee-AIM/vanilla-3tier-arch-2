pipeline {
    agent { label 'buildah' }

    options {
        disableConcurrentBuilds()
        timestamps()
    }

    parameters {
        booleanParam(
            name: 'FORCE_REBUILD',
            defaultValue: false,
            description: '변경 여부와 관계없이 이미지 6개 전체 빌드'
        )

        booleanParam(
            name: 'PUSH_MODEL_REGISTER',
            defaultValue: false,
            description: '모델 등록 이미지 빌드 및 Zot Registry Push'
        )
    }

    environment {
        REGISTRY = '10.10.2.12:5000'
        ZOT_PUSH = credentials('zot-push')
    }

    stages {

        // ==========================================
        // 1. 변경된 애플리케이션 감지
        // ==========================================
        stage('Detect changed applications') {
            steps {
                script {
                    env.IMAGE_TAG = "jenkins-${env.BUILD_NUMBER}"

                    def changed = sh(
                        returnStdout: true,
                        script: '''
                            set -eu

                            base="${GIT_PREVIOUS_SUCCESSFUL_COMMIT:-}"

                            if [ -z "$base" ] ||
                               ! git cat-file -e "$base^{commit}" 2>/dev/null ||
                               ! git merge-base --is-ancestor "$base" HEAD; then

                                echo __BUILD_ALL__
                            else
                                git diff --name-only "$base" HEAD
                            fi
                        '''
                    ).trim().readLines()

                    def all = params.FORCE_REBUILD ||
                              changed.contains('__BUILD_ALL__')

                    def paths = [
                        database: 'database/',
                        serve: 'backend/ml/serving/',
                        backend: 'backend/',
                        frontend: 'frontend/',
                        mlflow: 'mlflow/',
                        keycloak: 'keycloak/',
                        iot_recovery: 'iot-recovery-controller/'
                    ]

                    def selected = []

                    paths.each { app, prefix ->
                        if (all || changed.any {
                            it.startsWith(prefix)
                        }) {
                            selected.add(app)
                        }
                    }

                    env.CHANGED_IMAGES = selected.join(' ')

                    env.BUILD_DATABASE =
                        selected.contains('database').toString()

                    env.BUILD_SERVE =
                        selected.contains('serve').toString()

                    env.BUILD_BACKEND =
                        selected.contains('backend').toString()

                    env.BUILD_FRONTEND =
                        selected.contains('frontend').toString()

                    env.BUILD_MLFLOW =
                        selected.contains('mlflow').toString()

                    env.BUILD_KEYCLOAK =
                        selected.contains('keycloak').toString()

                    env.BUILD_IOT_RECOVERY =
                        selected.contains('iot_recovery').toString()

                    echo "=================================="
                    echo "IMAGE TAG: ${env.IMAGE_TAG}"
                    echo "CHANGED FILES: ${changed}"
                    echo "BUILD ALL: ${all}"
                    echo "BUILD TARGETS: ${env.CHANGED_IMAGES ?: '없음'}"
                    echo "=================================="
                }
            }
        }

        // ==========================================
        // 자동 테스트 및 Coverage 수집
        // ==========================================
        stage('Test and Coverage Analysis') {
            options {
                timeout(time: 30, unit: 'MINUTES')
            }
            steps {
                dir('.sonar-ci-reports') {
                    deleteDir()
                }

                sh 'bash sonarscripts/coverage.sh'

                script {
                    def statuses = readFile(
                        '.sonar-ci-reports/coverage-test-status.txt'
                    ).trim().tokenize()

                    if (statuses.size() != 2) {
                        error('Invalid automated test status file.')
                    }

                    env.FRONTEND_TEST_EXIT = statuses[0]
                    env.BACKEND_TEST_EXIT = statuses[1]
                }
            }
            post {
                always {
                    archiveArtifacts(
                        artifacts: '.sonar-ci-reports/**',
                        allowEmptyArchive: true
                    )
                }
            }
        }

        // ==========================================
        // SonarQube 정적 코드 분석
        // ==========================================
        stage('SonarQube Analysis') {
            options {
                timeout(time: 10, unit: 'MINUTES')
            }
            steps {
                script {
                    def scannerHome = tool 'sonar-scanner'

                    withSonarQubeEnv(
                        installationName: 'sonarqube',
                        credentialsId: 'sonarqube-token'
                    ) {
                        sh """
                            "${scannerHome}/bin/sonar-scanner" \\
                                -Dsonar.javascript.lcov.reportPaths=.sonar-ci-reports/lcov.info \\
                                -Dsonar.python.coverage.reportPaths=.sonar-ci-reports/coverage.xml
                        """
                    }
                }
            }
        }

        // ==========================================
        // Quality Gate 및 테스트 결과 검증
        // ==========================================
        stage('Quality Gate') {
            steps {
                script {
                    def qg

                    timeout(time: 10, unit: 'MINUTES') {
                        qg = waitForQualityGate(
                            abortPipeline: false,
                            webhookSecretId: 'sonarqube-webhook-secret'
                        )
                    }

                    echo "Quality Gate: ${qg.status}"
                    echo "Frontend Test: ${env.FRONTEND_TEST_EXIT}"
                    echo "Backend Test: ${env.BACKEND_TEST_EXIT}"

                    if (qg.status != 'OK') {
                        error("Quality Gate failed: ${qg.status}")
                    }

                    if (env.FRONTEND_TEST_EXIT != '0') {
                        error('Frontend tests failed.')
                    }

                    if (!(env.BACKEND_TEST_EXIT in ['0', '1'])) {
                        error('Backend test execution error.')
                    }
                }
            }
        }

        // ==========================================
        // Backend 테스트 실패 경고 (한시적 유예)
        // ==========================================
        stage('Backend Test Advisory') {
            when {
                expression {
                    env.BACKEND_TEST_EXIT == '1'
                }
            }
            steps {
                script {
                    currentBuild.description =
                        'Backend tests FAILED (advisory)'

                    catchError(
                        buildResult: 'SUCCESS',
                        stageResult: 'UNSTABLE',
                        catchInterruptions: false
                    ) {
                        error('Backend tests failed. Review test reports.')
                    }
                }
            }
        } 

        // ==========================================
        // 2. Database 이미지 빌드 및 Push
        // ==========================================
        stage('Build and push database') {
            when {
                expression { env.BUILD_DATABASE == 'true' }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/database:${IMAGE_TAG}"

                    buildah bud \
                        --format docker \
                        -f database/Containerfile.db \
                        -t "$IMAGE" \
                        database

                    set +x

                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT

                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin "$REGISTRY"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://$IMAGE"
                '''
            }
        }

        // ==========================================
        // 3. Serving 이미지 빌드 및 Push
        // ==========================================
        stage('Build and push serving') {
            when {
                expression { env.BUILD_SERVE == 'true' }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/serve:${IMAGE_TAG}"

                    buildah bud \
                        --format docker \
                        -f backend/ml/serving/Containerfile.serving \
                        -t "$IMAGE" \
                        backend/ml/serving

                    set +x

                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT

                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin "$REGISTRY"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://$IMAGE"
                '''
            }
        }

        // ==========================================
        // 4. Backend 이미지 빌드 및 Push
        // ==========================================
        stage('Build and push backend') {
            when {
                expression { env.BUILD_BACKEND == 'true' }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/backend:${IMAGE_TAG}"

                    buildah bud \
                        --pull=always \
                        --format docker \
                        -f backend/Containerfile.app \
                        -t "$IMAGE" \
                        backend

                    set +x

                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT

                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin "$REGISTRY"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://$IMAGE"
                '''
            }
        }

        // ==========================================
        // 5. Frontend 이미지 빌드 및 Push
        // ==========================================
        stage('Build and push frontend') {
            when {
                expression { env.BUILD_FRONTEND == 'true' }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/frontend:${IMAGE_TAG}"

                    buildah bud \
                        --format docker \
                        -f frontend/Containerfile.frontend \
                        -t "$IMAGE" \
                        frontend

                    set +x

                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT

                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin "$REGISTRY"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://$IMAGE"
                '''
            }
        }

        // ==========================================
        // 6. MLflow 이미지 빌드 및 Push
        // ==========================================
        stage('Build and push MLflow') {
            when {
                expression { env.BUILD_MLFLOW == 'true' }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/mlflow:${IMAGE_TAG}"

                    buildah bud \
                        --format docker \
                        -f mlflow/Containerfile.mlflow \
                        -t "$IMAGE" \
                        mlflow

                    set +x

                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT

                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin "$REGISTRY"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://$IMAGE"
                '''
            }
        }

        // ==========================================
        // 7. Keycloak 이미지 빌드 및 Push
        // ==========================================
        stage('Build and push Keycloak') {
            when {
                expression {
                    env.BUILD_KEYCLOAK == 'true'
                }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/keycloak:${IMAGE_TAG}"

                    buildah bud \
                        --format docker \
                        -f keycloak/Containerfile.keycloak \
                        -t "$IMAGE" \
                        keycloak

                    set +x

                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT

                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin "$REGISTRY"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://$IMAGE"
                '''
            }
        }

        // ==========================================
        // 8. IoT Recovery Controller 이미지 빌드 및 Push
        // ==========================================
        stage('Build and push IoT Recovery Controller') {
            when {
                expression { env.BUILD_IOT_RECOVERY == 'true' }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/iot-recovery-controller:${IMAGE_TAG}"

                    buildah bud \
                        --format docker \
                        -f iot-recovery-controller/Containerfile \
                        -t "$IMAGE" \
                        iot-recovery-controller

                    set +x

                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT

                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin "$REGISTRY"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://$IMAGE"
                '''
            }
        }

        // ==========================================
        // 9. Model Register 이미지 빌드 및 Push
        // ==========================================
        stage('Build and push model-register') {
            when {
                expression { params.PUSH_MODEL_REGISTER }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/model-register:onnx-v1"

                    echo "Building model-register image"

                    buildah bud \
                        --format docker \
                        -f mlflow/Containerfile.register \
                        -t "$IMAGE" \
                        .

                    echo "Model-register image build completed"

                    set +x

                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT

                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin "$REGISTRY"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://$IMAGE"

                    echo "Model-register image push completed"
                '''
            }
        }

        // ==========================================
        // 9. Deployment Repository 이미지 태그 갱신
        // ==========================================
        stage('Update deployment repository') {
            when {
                expression {
                    env.CHANGED_IMAGES?.trim()
                }
            }

            steps {
                dir('deployment-repo') {

                    deleteDir()

                    git branch: 'main',
                        credentialsId: 'gitea-deploy-write',
                        url: 'http://10.10.2.12:3000/aimgitea/aim-deploy.git'

                    withCredentials([
                        usernamePassword(
                            credentialsId: 'gitea-deploy-write',
                            usernameVariable: 'GITEA_USER',
                            passwordVariable: 'GITEA_PASSWORD'
                        )
                    ]) {

                        sh '''
                            set +x
                            set -eu

                            TAG="${IMAGE_TAG}"

                            echo "Deployment image tag: $TAG"

                            for component in $CHANGED_IMAGES; do

                                case "$component" in
                                    database)
                                        file=k8s/mysql-k8s.yaml
                                        ;;
                                    serve)
                                        file=k8s/serving-k8s.yaml
                                        ;;
                                    backend)
                                        file=k8s/backend-k8s.yaml
                                        ;;
                                    frontend)
                                        file=k8s/frontend-k8s.yaml
                                        ;;
                                    mlflow)
                                        file=k8s/mlflow-k8s.yaml
                                        ;;
                                    keycloak)
                                        file=auth/keycloak-k8s.yaml

                                        if [ ! -f "$file" ]; then
                                            echo "Keycloak deployment manifest not ready"
                                            continue
                                        fi

                                        if ! grep -Fq "image: ${REGISTRY}/aim/keycloak:" "$file"; then
                                            echo "Initial Keycloak deployment not configured"
                                            continue
                                        fi
                                        ;;
                                    iot_recovery)
                                        file=k8s/iot-recovery-controller.yaml
                                        ;;
                                    *)
                                        echo "Unknown component: $component"
                                        exit 1
                                        ;;
                                esac

                                echo "Updating $file"

                                sed -i -E \
                                  "s|(image: ${REGISTRY}/aim/[^:[:space:]]+:)[^[:space:]]+|\\1${TAG}|" \
                                  "$file"

                                git add -- "$file"

                            done

                            git config user.name "Jenkins"
                            git config user.email "jenkins@aim.local"

                            if git diff --cached --quiet; then
                                echo "배포 태그 변경 없음"
                                exit 0
                            fi

                            git commit -m "Deploy ${TAG}"

                            ASKPASS_FILE=$(mktemp)
                            trap 'rm -f "$ASKPASS_FILE"' EXIT

                            cat > "$ASKPASS_FILE" <<'ASKPASS'
#!/bin/sh
case "$1" in
    *Username*) printf '%s\\n' "$GITEA_USER" ;;
    *Password*) printf '%s\\n' "$GITEA_PASSWORD" ;;
esac
ASKPASS

                            chmod 700 "$ASKPASS_FILE"

                            GIT_ASKPASS="$ASKPASS_FILE" \
                            GIT_TERMINAL_PROMPT=0 \
                            git -c credential.helper= push origin HEAD:main
                        '''
                    }
                }
            }
        }
    }

    post {
        success {
            echo 'CI Pipeline completed successfully.'
            echo "Image tag: ${env.IMAGE_TAG}"
            echo "Built images: ${env.CHANGED_IMAGES}"
        }

        failure {
            echo 'CI Pipeline failed. Check the stage logs.'
        }

        always {
            echo 'Pipeline execution finished.'
        }
    }
}

