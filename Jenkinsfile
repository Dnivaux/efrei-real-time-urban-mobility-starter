// =============================================================================
// Pipeline CI/CD — Real-Time Urban Mobility Intelligence
// Checkout → Préparation → Lint → Tests (Python + React) → SonarQube → Quality Gate
// → Build Docker → Scan → Publication Docker Hub (amd64 + arm64) → Déploiement K8s → Vérification
//
// Credentials Jenkins requis (aucune valeur dans ce fichier) :
//   dockerhub-credentials  (Username/Password : identifiant + access token Docker Hub)
//   kubeconfig-k3s         (Secret file : kubeconfig du cluster K3s distant)
//   sonarqube-token        (Secret text, utilisé par la configuration « sonarqube »)
// =============================================================================
pipeline {
    agent any

    options {
        timestamps()
        timeout(time: 60, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
        disableConcurrentBuilds()
    }

    triggers {
        // Le job multibranche reçoit aussi les webhooks GitHub ; ce polling sert de
        // filet de sécurité si le serveur n'est pas joignable depuis Internet.
        pollSCM('H/5 * * * *')
    }

    parameters {
        booleanParam(name: 'DEPLOY', defaultValue: true, description: 'Déployer sur le cluster Kubernetes après publication')
        booleanParam(name: 'SKIP_TRIVY', defaultValue: false, description: 'Ignorer le scan de vulnérabilités des images')
        // Premier choix = valeur des builds automatiques (webhook / polling)
        choice(name: 'K8S_OVERLAY', choices: ['rpi', 'prod'], description: 'Overlay Kustomize : rpi (Raspberry Pi 5, 8 Go) ou prod (serveur 16 Go)')
    }

    environment {
        DOCKERHUB_NAMESPACE = "${env.DOCKERHUB_NAMESPACE ?: 'votre-compte-dockerhub'}"
        K8S_NAMESPACE       = 'mobility'
        APP_VERSION_BASE    = '1.0'
        // Images multi-architecture : amd64 (poste/serveur PC) + arm64 (Raspberry Pi 5)
        IMAGE_PLATFORMS     = 'linux/amd64,linux/arm64'
        BUILDX_BUILDER      = 'mobility-multiarch'
        TRIVY_IMAGE         = 'aquasec/trivy:0.58.0'
        PIP_CACHE_DIR       = "${WORKSPACE}/.cache/pip"
        npm_config_cache    = "${WORKSPACE}/.cache/npm"
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.GIT_SHORT = sh(script: 'git rev-parse --short=8 HEAD', returnStdout: true).trim()
                    env.IMAGE_TAG = "${env.APP_VERSION_BASE}.${env.BUILD_NUMBER}-${env.GIT_SHORT}"
                    currentBuild.displayName = "#${env.BUILD_NUMBER} ${env.IMAGE_TAG}"
                }
                echo "Branche : ${env.BRANCH_NAME ?: env.GIT_BRANCH} — tag des images : ${env.IMAGE_TAG}"
            }
        }

        stage('Préparation') {
            parallel {
                stage('Python') {
                    steps {
                        sh '''
                            python3.12 -m venv --clear .venv
                            .venv/bin/pip install --upgrade pip
                            .venv/bin/pip install -r requirements-dev.txt
                        '''
                    }
                }
                stage('Node') {
                    steps {
                        dir('frontend') { sh 'npm ci --no-audit --no-fund' }
                    }
                }
            }
        }

        stage('Lint & typage') {
            parallel {
                stage('Ruff') { steps { sh '.venv/bin/ruff check . && .venv/bin/ruff format --check .' } }
                stage('TypeScript') { steps { dir('frontend') { sh 'npm run typecheck' } } }
            }
        }

        stage('Tests') {
            parallel {
                stage('Python (pytest)') {
                    steps {
                        sh '''
                            mkdir -p reports
                            .venv/bin/pytest --cov --cov-report=xml --cov-report=term \
                                --junitxml=reports/junit-python.xml
                        '''
                    }
                }
                stage('React (vitest)') {
                    steps {
                        dir('frontend') {
                            sh 'npm run coverage'
                            // Chemins relatifs à la racine du dépôt pour SonarQube
                            sh "sed -i 's#^SF:src/#SF:frontend/src/#' coverage/lcov.info"
                            sh "sed -i 's#path=\"src/#path=\"frontend/src/#' coverage/sonar-report.xml"
                        }
                    }
                }
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/junit-python.xml,frontend/coverage/junit.xml'
                    archiveArtifacts allowEmptyArchive: true, artifacts: 'reports/**,frontend/coverage/lcov.info'
                }
            }
        }

        stage('Analyse SonarQube') {
            steps {
                withSonarQubeEnv('sonarqube') {
                    sh "sonar-scanner -Dsonar.projectVersion=${env.IMAGE_TAG} -Dsonar.scm.revision=${env.GIT_COMMIT}"
                }
            }
        }

        stage('Quality Gate') {
            steps {
                timeout(time: 10, unit: 'MINUTES') {
                    // Bloque la suite du pipeline si le Quality Gate échoue
                    waitForQualityGate abortPipeline: true
                }
            }
        }

        stage('Build Docker') {
            steps {
                script {
                    def images = [
                        [name: 'mobility-api',      file: 'backend/Dockerfile'],
                        [name: 'mobility-etl',      file: 'data_pipeline/Dockerfile'],
                        [name: 'mobility-frontend', file: 'frontend/Dockerfile'],
                    ]
                    images.each { img ->
                        sh """
                            docker build --pull \
                              --build-arg APP_VERSION=${env.IMAGE_TAG} \
                              --build-arg GIT_COMMIT=${env.GIT_COMMIT} \
                              -f ${img.file} \
                              -t ${env.DOCKERHUB_NAMESPACE}/${img.name}:${env.IMAGE_TAG} \
                              -t ${env.DOCKERHUB_NAMESPACE}/${img.name}:sha-${env.GIT_SHORT} .
                        """
                    }
                }
            }
        }

        stage('Scan des images (Trivy)') {
            when { expression { !params.SKIP_TRIVY } }
            steps {
                script {
                    ['mobility-api', 'mobility-etl', 'mobility-frontend'].each { name ->
                        sh """
                            docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
                              ${env.TRIVY_IMAGE} image --quiet --no-progress \
                              --severity CRITICAL --ignore-unfixed --exit-code 1 \
                              ${env.DOCKERHUB_NAMESPACE}/${name}:${env.IMAGE_TAG}
                        """
                    }
                }
            }
        }

        stage('Publication Docker Hub') {
            when { anyOf { branch 'dev'; branch 'main'; expression { env.GIT_BRANCH?.endsWith('/dev') || env.GIT_BRANCH?.endsWith('/main') } } }
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-credentials',
                                                  usernameVariable: 'DOCKERHUB_USER',
                                                  passwordVariable: 'DOCKERHUB_TOKEN')]) {
                    sh 'echo "$DOCKERHUB_TOKEN" | docker login -u "$DOCKERHUB_USER" --password-stdin'
                    // Builder BuildKit « docker-container » : seul pilote capable de produire un
                    // manifest multi-architecture. L'arm64 est émulé par QEMU (binfmt), enregistré
                    // ici s'il manque (l'enregistrement est perdu au redémarrage de l'hôte).
                    sh '''
                        docker run --rm --privileged tonistiigi/binfmt | grep -q '"linux/arm64"' \
                          || docker run --rm --privileged tonistiigi/binfmt --install arm64
                        docker buildx inspect "$BUILDX_BUILDER" >/dev/null 2>&1 \
                          || docker buildx create --name "$BUILDX_BUILDER" --driver docker-container
                        docker buildx inspect --bootstrap "$BUILDX_BUILDER" | grep -q 'linux/arm64' \
                          || { echo "Le builder $BUILDX_BUILDER ne sait pas construire pour linux/arm64"; exit 1; }
                    '''
                    script {
                        def images = [
                            [name: 'mobility-api',      file: 'backend/Dockerfile'],
                            [name: 'mobility-etl',      file: 'data_pipeline/Dockerfile'],
                            [name: 'mobility-frontend', file: 'frontend/Dockerfile'],
                        ]
                        images.each { img ->
                            // Même Dockerfile, mêmes arguments et mêmes tags que l'image scannée :
                            // le tag pointe désormais sur un index amd64 + arm64.
                            sh """
                                docker buildx build --builder ${env.BUILDX_BUILDER} \
                                  --platform ${env.IMAGE_PLATFORMS} --pull --push \
                                  --build-arg APP_VERSION=${env.IMAGE_TAG} \
                                  --build-arg GIT_COMMIT=${env.GIT_COMMIT} \
                                  -f ${img.file} \
                                  -t ${env.DOCKERHUB_NAMESPACE}/${img.name}:${env.IMAGE_TAG} \
                                  -t ${env.DOCKERHUB_NAMESPACE}/${img.name}:sha-${env.GIT_SHORT} .
                            """
                        }
                        // Le stage « Scan » a contrôlé la variante amd64 ; on contrôle aussi la
                        // variante arm64 réellement déployée sur le Raspberry Pi. Un échec arrête le
                        // pipeline AVANT le déploiement (identifiants passés par variables, jamais en clair).
                        if (!params.SKIP_TRIVY) {
                            images.each { img ->
                                sh """
                                    TRIVY_USERNAME="\$DOCKERHUB_USER" TRIVY_PASSWORD="\$DOCKERHUB_TOKEN" \
                                    docker run --rm -e TRIVY_USERNAME -e TRIVY_PASSWORD ${env.TRIVY_IMAGE} \
                                      image --platform linux/arm64 --quiet --no-progress \
                                      --severity CRITICAL --ignore-unfixed --exit-code 1 \
                                      ${env.DOCKERHUB_NAMESPACE}/${img.name}:${env.IMAGE_TAG}
                                """
                            }
                        }
                    }
                }
            }
            post { always { sh 'docker logout || true' } }
        }

        stage('Déploiement Kubernetes') {
            when {
                allOf {
                    expression { params.DEPLOY }
                    anyOf { branch 'dev'; branch 'main'; expression { env.GIT_BRANCH?.endsWith('/dev') || env.GIT_BRANCH?.endsWith('/main') } }
                }
            }
            steps {
                withCredentials([file(credentialsId: 'kubeconfig-k3s', variable: 'KUBECONFIG')]) {
                    sh "scripts/deploy.sh ${env.IMAGE_TAG} ${params.K8S_OVERLAY}"
                }
            }
        }

        stage('Vérification') {
            when {
                allOf {
                    expression { params.DEPLOY }
                    anyOf { branch 'dev'; branch 'main'; expression { env.GIT_BRANCH?.endsWith('/dev') || env.GIT_BRANCH?.endsWith('/main') } }
                }
            }
            steps {
                withCredentials([file(credentialsId: 'kubeconfig-k3s', variable: 'KUBECONFIG')]) {
                    sh 'scripts/verify-deployment.sh'
                }
            }
        }
    }

    post {
        success {
            echo "Version ${env.IMAGE_TAG} testée, analysée, publiée et déployée."
        }
        failure {
            echo 'Échec du pipeline : consulter l’étape en rouge. En cas de déploiement défaillant : scripts/rollback.sh'
        }
        always {
            sh "docker image prune -f --filter 'until=72h' || true"
            sh "docker buildx prune --builder ${env.BUILDX_BUILDER} -f --filter 'until=72h' || true"
        }
    }
}
