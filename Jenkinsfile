pipeline {
    agent { label 'buildah' }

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
        REGISTRY = 'aim-registry.lab.terminal-lab.kr'
        ZOT_PUSH = credentials('zot-push')
    }

    stages {

        stage('Detect changed applications') {
            steps {
                script {
                    def revision = sh(
                        returnStdout: true,
                        script: 'git rev-parse --short=12 HEAD'
                    ).trim()
                    env.IMAGE_TAG = env.BRANCH_NAME == 'main'
                        ? "jenkins-${env.BUILD_NUMBER}"
                        : "test-${revision}-${env.BUILD_NUMBER}"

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
                        mlflow: 'mlflow/'
                    ]

                    def selected = []
                    paths.each { app, prefix ->
                        if (all || changed.any { it.startsWith(prefix) }) {
                            selected.add(app)
                        }
                    }

                    env.CHANGED_IMAGES = selected.join(' ')
                    env.BUILD_DATABASE = selected.contains('database').toString()
                    env.BUILD_SERVE = selected.contains('serve').toString()
                    env.BUILD_BACKEND = selected.contains('backend').toString()
                    env.BUILD_FRONTEND = selected.contains('frontend').toString()
                    env.BUILD_MLFLOW = selected.contains('mlflow').toString()

                    echo "빌드 대상: ${env.CHANGED_IMAGES ?: '없음'}"
                }
            }
        }

        stage('Build and push database') {
            when { expression { env.BUILD_DATABASE == 'true' } }
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/database:${IMAGE_TAG}"
                    buildah bud --format docker -f database/Containerfile.db -t "$IMAGE" database
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin 10.250.252.210:5000
                    buildah push --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }

        stage('Build and push serving') {
            when { expression { env.BUILD_SERVE == 'true' } }
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/serve:${IMAGE_TAG}"
                    buildah bud --format docker -f backend/ml/serving/Containerfile.serving -t "$IMAGE" backend/ml/serving
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin 10.250.252.210:5000
                    buildah push --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }

        stage('Build and push backend') {
            when { expression { env.BUILD_BACKEND == 'true' } }
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/backend:${IMAGE_TAG}"
                    buildah bud --pull=always --format docker -f backend/Containerfile.app -t "$IMAGE" backend
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin 10.250.252.210:5000
                    buildah push --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }

        stage('Build and push frontend') {
            when { expression { env.BUILD_FRONTEND == 'true' } }
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/frontend:${IMAGE_TAG}"
                    buildah bud --format docker -f frontend/Containerfile.frontend -t "$IMAGE" frontend
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin 10.250.252.210:5000
                    buildah push --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }

        stage('Build and push MLflow') {
            when { expression { env.BUILD_MLFLOW == 'true' } }
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/mlflow:${IMAGE_TAG}"
                    buildah bud --format docker -f mlflow/Containerfile.mlflow -t "$IMAGE" mlflow
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PUSH_PSW" | buildah login \
                        --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_PUSH_USR" \
                        --password-stdin 10.250.252.210:5000
                    buildah push --tls-verify=false \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }
        stage('Update deployment repository') {
            when {
                expression {
                    env.BRANCH_NAME == 'main' && env.CHANGED_IMAGES?.trim()
                }
            }
            steps {
                dir('deployment-repo') {
                    deleteDir()
                    git branch: 'main',
                        credentialsId: 'gitea-deploy-write',
                        url: 'http://git-aim.lab.terminal-lab.kr/aimgitea/aim-deploy.git'

                    withCredentials([usernamePassword(
                        credentialsId: 'gitea-deploy-write',
                        usernameVariable: 'GITEA_USER',
                        passwordVariable: 'GITEA_PASSWORD'
                    )]) {
                        sh '''
                            set +x
                            set -eu
                            TAG="${IMAGE_TAG}"

                            for component in $CHANGED_IMAGES; do
                                case "$component" in
                                    database) file=k8s/mysql-k8s.yaml ;;
                                    serve) file=k8s/serving-k8s.yaml ;;
                                    backend) file=k8s/backend-k8s.yaml ;;
                                    frontend) file=k8s/frontend-k8s.yaml ;;
                                    mlflow) file=k8s/mlflow-k8s.yaml ;;
                                    *) exit 1 ;;
                                esac
                                sed -i -E \
                                  "s|(image: ${REGISTRY}/aim/[^:[:space:]]+:)[^[:space:]]+|\\1${TAG}|" \
                                  "$file"
                            done

                            git config user.name "Jenkins"
                            git config user.email "jenkins@aim.local"
                            git add k8s/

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
    *Username*) printf '%s\n' "$GITEA_USER" ;;
    *Password*) printf '%s\n' "$GITEA_PASSWORD" ;;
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
}
