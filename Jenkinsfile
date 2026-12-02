pipeline {
    agent { label 'buildah' }

    stages {
        stage('Verify Buildah agent') {
            steps {
                sh '''
                    echo "Agent host: $(hostname)"
                    whoami
                    buildah --version
                    buildah info >/dev/null
                    echo "Rootless Buildah OK"
                '''
            }
        }
    }
}
