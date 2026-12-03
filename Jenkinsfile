pipeline {
    agent { label 'buildah' }

    options {
        disableConcurrentBuilds()
    }

    environment {
        REGISTRY = 'aim-registry.lab.terminal-lab.kr'
    }

    stages {
        stage('Build and push database') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/database:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f database/Containerfile.db -t "$IMAGE" database
                    buildah push --tls-verify=false "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }

        stage('Build and push serving') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/serve:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f backend/ml/serving/Containerfile.serving -t "$IMAGE" backend/ml/serving
                    buildah push --tls-verify=false "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }

        stage('Build and push backend') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/backend:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f backend/Containerfile.app -t "$IMAGE" backend
                    buildah push --tls-verify=false "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }

        stage('Build and push frontend') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/frontend:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f frontend/Containerfile.frontend -t "$IMAGE" frontend
                    buildah push --tls-verify=false "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }

        stage('Build and push MLflow') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/mlflow:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f mlflow/Containerfile.mlflow -t "$IMAGE" mlflow
                    buildah push --tls-verify=false "$IMAGE" "docker://10.250.252.210:5000/aim/${IMAGE##*/}"
                '''
            }
        }
        stage('Update deployment repository') {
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
                            TAG="jenkins-${BUILD_NUMBER}"

                            for file in k8s/*-k8s.yaml; do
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
