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
        REGISTRY = 'kang-zot.lab.terminal-lab.kr'
    }

    stages {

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
                withCredentials([
                    usernamePassword(
                        credentialsId: 'zot-push',
                        usernameVariable: 'ZOT_USER',
                        passwordVariable: 'ZOT_PASSWORD'
                    )
                ]) {
                    sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/database:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f database/Containerfile.db -t "$IMAGE" database
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PASSWORD" | buildah login \
                        --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_USER" \
                        --password-stdin kang-zot.lab.terminal-lab.kr
                    buildah push --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://kang-zot.lab.terminal-lab.kr/aim/${IMAGE##*/}"
                '''
                }
            }
        }

        stage('Build and push serving') {
            when { expression { env.BUILD_SERVE == 'true' } }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'zot-push',
                        usernameVariable: 'ZOT_USER',
                        passwordVariable: 'ZOT_PASSWORD'
                    )
                ]) {
                    sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/serve:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f backend/ml/serving/Containerfile.serving -t "$IMAGE" backend/ml/serving
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PASSWORD" | buildah login \
                        --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_USER" \
                        --password-stdin kang-zot.lab.terminal-lab.kr
                    buildah push --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://kang-zot.lab.terminal-lab.kr/aim/${IMAGE##*/}"
                '''
                }
            }
        }

        stage('Build and push backend') {
            when { expression { env.BUILD_BACKEND == 'true' } }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'zot-push',
                        usernameVariable: 'ZOT_USER',
                        passwordVariable: 'ZOT_PASSWORD'
                    )
                ]) {
                    sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/backend:jenkins-${BUILD_NUMBER}"
                    buildah bud --pull=always --format docker -f backend/Containerfile.app -t "$IMAGE" backend
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PASSWORD" | buildah login \
                        --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_USER" \
                        --password-stdin kang-zot.lab.terminal-lab.kr
                    buildah push --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://kang-zot.lab.terminal-lab.kr/aim/${IMAGE##*/}"
                '''
                }
            }
        }

        stage('Build and push frontend') {
            when { expression { env.BUILD_FRONTEND == 'true' } }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'zot-push',
                        usernameVariable: 'ZOT_USER',
                        passwordVariable: 'ZOT_PASSWORD'
                    )
                ]) {
                    sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/frontend:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f frontend/Containerfile.frontend -t "$IMAGE" frontend
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PASSWORD" | buildah login \
                        --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_USER" \
                        --password-stdin kang-zot.lab.terminal-lab.kr
                    buildah push --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://kang-zot.lab.terminal-lab.kr/aim/${IMAGE##*/}"
                '''
                }
            }
        }

        stage('Build and push MLflow') {
            when { expression { env.BUILD_MLFLOW == 'true' } }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'zot-push',
                        usernameVariable: 'ZOT_USER',
                        passwordVariable: 'ZOT_PASSWORD'
                    )
                ]) {
                    sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/mlflow:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f mlflow/Containerfile.mlflow -t "$IMAGE" mlflow
                    set +x
                    AUTH_DIR=$(mktemp -d)
                    trap 'rm -rf "$AUTH_DIR"' EXIT
                    printf '%s' "$ZOT_PASSWORD" | buildah login \
                        --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        --username "$ZOT_USER" \
                        --password-stdin kang-zot.lab.terminal-lab.kr
                    buildah push --tls-verify=true \
                        --authfile "$AUTH_DIR/auth.json" \
                        "$IMAGE" "docker://kang-zot.lab.terminal-lab.kr/aim/${IMAGE##*/}"
                '''
                }
            }
        }
        stage('Update deployment repository') {
            when { expression { env.CHANGED_IMAGES?.trim() } }
            steps {
                dir('deployment-repo') {
                    deleteDir()
                    git branch: 'jikang',
                        credentialsId: 'gitea-deploy-write',
                        url: 'https://git-aim.lab.terminal-lab.kr/aimgitea/aim-deploy.git'

                    withCredentials([usernamePassword(
                        credentialsId: 'gitea-deploy-write',
                        usernameVariable: 'GITEA_USER',
                        passwordVariable: 'GITEA_PASSWORD'
                    )]) {
                        sh '''
                            set +x
                            set -eu
                            TAG="jenkins-${BUILD_NUMBER}"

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
                            git -c credential.helper= push origin HEAD:jikang
                        '''
                    }
                }
            }
        }

    }
}
