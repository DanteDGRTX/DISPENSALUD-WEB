pipeline {
    agent { label 'dispensalud-ci' }
    options {
        skipDefaultCheckout(true)
        disableConcurrentBuilds()
        timeout(time: 45, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '15', artifactNumToKeepStr: '5'))
    }
    parameters {
        booleanParam(name: 'RUN_SONAR', defaultValue: true, description: 'Desactivar solo para diagnosticar CI; no acredita Lab 14.')
        string(name: 'SONAR_HOST_URL', defaultValue: 'http://ci-gateway:9000', description: 'Servidor SonarQube accesible desde la red privada del agente EC2.')
    }
    triggers { githubPush() }
    environment {
        CI = 'true'
        PYTHONUNBUFFERED = '1'
        SONAR_HOST_URL = "${params.SONAR_HOST_URL}"
    }
    stages {
        stage('Checkout') { steps { checkout scm } }
        stage('Install') {
            steps {
                sh 'python3.13 -m venv web/.venv'
                sh 'web/.venv/bin/python -m pip install -r web/requirements-ci.txt'
                dir('web') {
                    sh 'npm ci --no-audit --no-fund'
                    sh '''
                        if node -e 'const fs=require("node:fs"); const {chromium}=require("playwright"); process.exit(fs.existsSync(chromium.executablePath()) ? 0 : 1)'; then
                            echo 'Chromium fijado ya presente en el agente'
                        else
                            npx playwright install chromium
                        fi
                    '''
                }
            }
        }
        stage('Static checks') { steps { sh 'web/.venv/bin/python scripts/ci.py check' } }
        stage('Build') { steps { sh 'web/.venv/bin/python scripts/ci.py build' } }
        stage('Test and coverage') { steps { sh 'web/.venv/bin/python scripts/ci.py test' } }
        stage('Integration regressions') {
            steps {
                sh '''
                    web/.venv/bin/python -m coverage run --parallel-mode scripts/ci.py integration
                    web/.venv/bin/python -m coverage combine --append
                    web/.venv/bin/python -m coverage xml
                '''
            }
        }
        stage('SonarQube Quality Gate') {
            when { expression { params.RUN_SONAR } }
            steps {
                withCredentials([string(credentialsId: 'dispensalud-sonar', variable: 'SONAR_TOKEN')]) {
                    sh 'web/.venv/bin/python scripts/sonar_scan.py'
                }
            }
        }
        stage('Package') { steps { sh 'web/.venv/bin/python scripts/ci.py package' } }
    }
    post {
        always {
            junit testResults: 'build/ci/reports/**/*.xml,spring/**/target/surefire-reports/TEST-*.xml', allowEmptyResults: true
            archiveArtifacts artifacts: 'build/ci/*-result.json,build/ci/reports/**/*.xml,build/ci/coverage/**/*,build/ci/package/*', allowEmptyArchive: true, fingerprint: true
        }
        success { echo 'Build, pruebas y paquete completados. Publicación y despliegue son una fase posterior.' }
        failure { echo 'Revisar reportes y logs del paso fallido; no se ejecutó ningún despliegue.' }
    }
}
