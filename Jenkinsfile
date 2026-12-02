pipeline {
    agent { label 'buildah' }

    environment {
        REGISTRY = 'aim-registry.lab.terminal-lab.kr'
    }

    stages {
        stage('Build and push frontend image') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/frontend:jenkins-${BUILD_NUMBER}"

                    buildah bud --format docker \
                        -f frontend/Containerfile.frontend \
                        -t "$IMAGE" \
                        frontend

                    buildah push --tls-verify=false \
                        "$IMAGE" \
                        "docker://$IMAGE"
                '''
            }
        }
    }
}
