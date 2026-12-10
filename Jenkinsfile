
pipeline {
    agent {
        label 'buildah'
    }


    options {
        disableConcurrentBuilds()
    }

    parameters {
        booleanParam(
            name: 'FORCE_REBUILD',
            defaultValue: false,
            description: '변경 여부와 관계없이 이미지 5개 전체 빌드'
        )
    }

    environment {
        // Zot Registry
        REGISTRY = 'koo-registry.lab.terminal-lab.kr:5000'
        ZOT_PUSH_HOST = 'koo-registry.lab.terminal-lab.kr:5000'

        // Git branch
        DEPLOY_BRANCH = 'kms'

        // Credentials
        ZOT_PUSH = credentials('zot-push')
    }

    stages {

        // ==========================================
        // 1. 변경된 애플리케이션 감지
        // ==========================================
        stage('Detect changed applications') {
            steps {
                script {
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

                    def selected = []

                    // Database
                    if (all || changed.any {
                        it.startsWith('database/')
                    }) {
                        selected.add('database')
                    }

                    // Serving
                    if (all || changed.any {
                        it.startsWith('backend/ml/serving/')
                    }) {
                        selected.add('serve')
                    }

                    // Backend (Serving 경로 제외)
                    if (all || changed.any {
                        it.startsWith('backend/') &&
                        !it.startsWith('backend/ml/serving/')
                    }) {
                        selected.add('backend')
                    }

                    // Frontend
                    if (all || changed.any {
                        it.startsWith('frontend/')
                    }) {
                        selected.add('frontend')
                    }

                    // MLflow
                    if (all || changed.any {
                        it.startsWith('mlflow/')
                    }) {
                        selected.add('mlflow')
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

                    echo "변경된 파일: ${changed}"
                    echo "빌드 대상: ${env.CHANGED_IMAGES ?: '없음'}"
                }
            }
        }


        // ==========================================
        // 2. Database Build & Push
        // ==========================================
        stage('Build and push database') {
            when {
                expression {
                    env.BUILD_DATABASE == 'true'
                }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/database:jenkins-${BUILD_NUMBER}"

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
                        --password-stdin "$ZOT_PUSH_HOST"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://${ZOT_PUSH_HOST}/aim/${IMAGE##*/}"
                '''
            }
        }


        // ==========================================
        // 3. Serving Build & Push
        // ==========================================
        stage('Build and push serving') {
            when {
                expression {
                    env.BUILD_SERVE == 'true'
                }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/serve:jenkins-${BUILD_NUMBER}"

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
                        --password-stdin "$ZOT_PUSH_HOST"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://${ZOT_PUSH_HOST}/aim/${IMAGE##*/}"
                '''
            }
        }


        // ==========================================
        // 4. Backend Build & Push
        // ==========================================
        stage('Build and push backend') {
            when {
                expression {
                    env.BUILD_BACKEND == 'true'
                }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/backend:jenkins-${BUILD_NUMBER}"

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
                        --password-stdin "$ZOT_PUSH_HOST"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://${ZOT_PUSH_HOST}/aim/${IMAGE##*/}"
                '''
            }
        }


        // ==========================================
        // 5. Frontend Build & Push
        // ==========================================
        stage('Build and push frontend') {
            when {
                expression {
                    env.BUILD_FRONTEND == 'true'
                }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/frontend:jenkins-${BUILD_NUMBER}"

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
                        --password-stdin "$ZOT_PUSH_HOST"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://${ZOT_PUSH_HOST}/aim/${IMAGE##*/}"
                '''
            }
        }


        // ==========================================
        // 6. MLflow Build & Push
        // ==========================================
        stage('Build and push MLflow') {
            when {
                expression {
                    env.BUILD_MLFLOW == 'true'
                }
            }

            steps {
                sh '''
                    set -eu

                    IMAGE="${REGISTRY}/aim/mlflow:jenkins-${BUILD_NUMBER}"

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
                        --password-stdin "$ZOT_PUSH_HOST"

                    buildah push \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" \
                        "docker://${ZOT_PUSH_HOST}/aim/${IMAGE##*/}"
                '''
            }
        }


        // ==========================================
        // 7. Deployment Repository Update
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

                    // aim-deploy의 kms 브랜치 Checkout
                    git branch: 'kms',
                        credentialsId: 'gitea-deploy-write',
                        url: 'http://git-aim.lab.terminal-lab.kr/aimgitea/aim-deploy.git'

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

                            TAG="jenkins-${BUILD_NUMBER}"

                            echo "배포 이미지 태그: $TAG"

                            // IMAGE TAG UPDATE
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
                                    *)
                                        echo "Unknown component: $component"
                                        exit 1
                                        ;;
                                esac

                                if [ ! -f "$file" ]; then
                                    echo "YAML 파일을 찾을 수 없음: $file"
                                    exit 1
                                fi

                                sed -i -E \
                                  "s|(image: ${REGISTRY}/aim/[^:[:space:]]+:)[^[:space:]]+|\\1${TAG}|" \
                                  "$file"

                                echo "Updated: $file"
                            done

                            // GIT COMMIT
                            git config user.name "Jenkins"
                            git config user.email "jenkins@aim.local"

                            git add k8s/

                            if git diff --cached --quiet; then
                                echo "배포 태그 변경 없음"
                                exit 0
                            fi

                            git commit -m "Deploy ${TAG}"

                            // GIT PUSH AUTHENTICATION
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
                            git -c credential.helper= push origin HEAD:kms

                            echo "aim-deploy kms 브랜치 Push 완료"
                        '''
                    }
                }
            }
        }
    }
}

