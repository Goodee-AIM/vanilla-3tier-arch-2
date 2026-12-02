pipeline {
    agent { label 'buildah' }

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
                    buildah push --tls-verify=false "$IMAGE" "docker://$IMAGE"
                '''
            }
        }

        stage('Build and push serving') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/serve:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f backend/ml/serving/Containerfile.serving -t "$IMAGE" backend/ml/serving
                    buildah push --tls-verify=false "$IMAGE" "docker://$IMAGE"
                '''
            }
        }

        stage('Build and push backend') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/backend:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f backend/Containerfile.app -t "$IMAGE" backend
                    buildah push --tls-verify=false "$IMAGE" "docker://$IMAGE"
                '''
            }
        }

        stage('Build and push frontend') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/frontend:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f frontend/Containerfile.frontend -t "$IMAGE" frontend
                    buildah push --tls-verify=false "$IMAGE" "docker://$IMAGE"
                '''
            }
        }

        stage('Build and push MLflow') {
            steps {
                sh '''
                    set -eu
                    IMAGE="${REGISTRY}/aim/mlflow:jenkins-${BUILD_NUMBER}"
                    buildah bud --format docker -f mlflow/Containerfile.mlflow -t "$IMAGE" mlflow
                    buildah push --tls-verify=false "$IMAGE" "docker://$IMAGE"
                '''
            }
        }
    }
}
