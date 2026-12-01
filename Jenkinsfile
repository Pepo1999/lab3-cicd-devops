// ===========================================================================
// Pipeline de Entrega Continua (CD) - lab3-cicd-devops
// Flujo: Checkout -> Install & Test -> Build -> Security Scan -> Push
//        -> Aprobación (solo prod) -> Deploy (compose | k8s) -> Smoke Test
// Requisitos en Jenkins: plugins Pipeline, Git, Credentials Binding,
// Timestamper, Workspace Cleanup; Docker CLI disponible en el agente.
// Credenciales: 'dockerhub-credentials' (usuario + access token)
//               'kubeconfig' (archivo secreto, solo para despliegue en k8s)
// ===========================================================================
pipeline {
    agent any

    parameters {
        choice(name: 'DEPLOY_ENV', choices: ['dev', 'qa', 'prod'],
               description: 'Entorno destino del despliegue')
        choice(name: 'DEPLOY_TARGET', choices: ['docker-compose', 'kubernetes'],
               description: 'Plataforma de despliegue (entorno agnóstico)')
        booleanParam(name: 'SKIP_DEPLOY', defaultValue: false,
                     description: 'Solo construir y publicar la imagen, sin desplegar')
    }

    environment {
        DOCKERHUB_USER = 'pepo1999'                 // CAMBIAR por tu usuario de DockerHub
        APP_NAME       = 'lab3-cicd-devops'
        IMAGE_NAME     = "${DOCKERHUB_USER}/${APP_NAME}"
        TRIVY_VERSION  = '0.76.2'                   // versión fijada para builds reproducibles
    }

    options {
        timeout(time: 30, unit: 'MINUTES')          // evita jobs colgados
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timestamps()
        disableConcurrentBuilds()                   // un despliegue a la vez
    }

    stages {
        // -------------------------------------------------------------------
        // 1. Checkout: clona el repositorio y calcula el tag inmutable
        //    de la imagen (BUILD_NUMBER + SHA corto) para trazabilidad.
        // -------------------------------------------------------------------
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.GIT_SHORT_SHA = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    env.IMAGE_TAG     = "${env.BUILD_NUMBER}-${env.GIT_SHORT_SHA}"
                    // Los parámetros se copian a variables propias: en el primer build de un
                    // job Jenkins aún no los exporta al shell y llegarían vacíos a los "sh".
                    env.TARGET_ENV    = params.DEPLOY_ENV ?: 'dev'
                    env.TARGET        = params.DEPLOY_TARGET ?: 'docker-compose'
                    env.K8S_NAMESPACE = "lab3-${env.TARGET_ENV}"
                    env.HOST_PORT     = [dev: '8081', qa: '8082', prod: '8083'][env.TARGET_ENV]
                    currentBuild.displayName = "#${env.BUILD_NUMBER} ${env.TARGET_ENV} ${env.IMAGE_TAG}"
                }
                echo "Imagen a construir: ${IMAGE_NAME}:${IMAGE_TAG}"
            }
        }

        // -------------------------------------------------------------------
        // 2. Install & Test: revalidación rápida (lint + pruebas) usando la
        //    etapa 'test' del Dockerfile. No exige Python en el agente y
        //    garantiza que se prueba exactamente lo que se empaqueta.
        // -------------------------------------------------------------------
        stage('Install & Test') {
            steps {
                sh 'docker build --target test -t ${APP_NAME}:test-${IMAGE_TAG} .'
            }
        }

        // -------------------------------------------------------------------
        // 3. Build Docker Image: construye la imagen final (runtime) con
        //    tag versionado y tag móvil por entorno (p. ej. dev-latest).
        // -------------------------------------------------------------------
        stage('Build Docker Image') {
            steps {
                sh '''
                    docker build --target runtime \
                      --build-arg APP_VERSION=${IMAGE_TAG} \
                      -t ${IMAGE_NAME}:${IMAGE_TAG} \
                      -t ${IMAGE_NAME}:${TARGET_ENV}-latest .
                '''
            }
        }

        // -------------------------------------------------------------------
        // 4. Security Scan: escaneo de vulnerabilidades con Trivy antes de
        //    publicar. En prod las CRITICAL bloquean el pipeline; en dev/qa
        //    solo se reportan. Base para los conectores de seguridad (fase 2).
        // -------------------------------------------------------------------
        stage('Security Scan') {
            steps {
                script {
                    def exitCode = env.TARGET_ENV == 'prod' ? '1' : '0'
                    sh """
                        docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
                          aquasec/trivy:${TRIVY_VERSION} image \
                          --severity HIGH,CRITICAL --ignore-unfixed --no-progress \
                          --exit-code ${exitCode} \
                          ${IMAGE_NAME}:${IMAGE_TAG}
                    """
                }
            }
        }

        // -------------------------------------------------------------------
        // 5. Push to Registry: publica en DockerHub. Las credenciales se
        //    inyectan con withCredentials (nunca en el código) y el token
        //    se pasa por stdin para que no quede en el historial del proceso.
        // -------------------------------------------------------------------
        stage('Push to Registry') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-credentials',
                                                  usernameVariable: 'DH_USER',
                                                  passwordVariable: 'DH_TOKEN')]) {
                    sh '''
                        echo "$DH_TOKEN" | docker login -u "$DH_USER" --password-stdin
                        docker push ${IMAGE_NAME}:${IMAGE_TAG}
                        docker push ${IMAGE_NAME}:${TARGET_ENV}-latest
                    '''
                }
            }
        }

        // -------------------------------------------------------------------
        // 6. Approval: puerta manual obligatoria antes de producción.
        // -------------------------------------------------------------------
        stage('Approval') {
            when { expression { env.TARGET_ENV == 'prod' && !params.SKIP_DEPLOY } }
            steps {
                timeout(time: 15, unit: 'MINUTES') {
                    input message: "¿Desplegar ${IMAGE_NAME}:${IMAGE_TAG} en PRODUCCIÓN?", ok: 'Desplegar'
                }
            }
        }

        // -------------------------------------------------------------------
        // 7. Deploy (agnóstico): la misma imagen se despliega en Docker
        //    Compose (local/VM) o en Kubernetes según DEPLOY_TARGET.
        //    En k8s el manifiesto usa un placeholder que se reemplaza por
        //    el tag inmutable y se espera el rollout.
        // -------------------------------------------------------------------
        stage('Deploy') {
            when { expression { !params.SKIP_DEPLOY } }
            steps {
                script {
                    if (env.TARGET == 'kubernetes') {
                        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
                            sh '''
                                kubectl create namespace ${K8S_NAMESPACE} --dry-run=client -o yaml | kubectl apply -f -
                                sed "s|IMAGE_PLACEHOLDER|${IMAGE_NAME}:${IMAGE_TAG}|; s|ENV_PLACEHOLDER|${TARGET_ENV}|" \
                                  k8s/deployment.yaml | kubectl apply -n ${K8S_NAMESPACE} -f -
                                kubectl apply -n ${K8S_NAMESPACE} -f k8s/service.yaml
                                kubectl rollout status deployment/${APP_NAME} -n ${K8S_NAMESPACE} --timeout=120s
                            '''
                        }
                    } else {
                        sh '''
                            export IMAGE=${IMAGE_NAME}:${IMAGE_TAG} DEPLOY_ENV=${TARGET_ENV}
                            docker compose -p lab3-${TARGET_ENV} -f docker-compose.yml up -d --remove-orphans
                        '''
                    }
                }
            }
        }

        // -------------------------------------------------------------------
        // 8. Smoke Test: verifica que la versión desplegada responde en
        //    /health. Se ejecuta desde un contenedor en la misma red, así
        //    funciona igual con Jenkins dentro de Docker.
        // -------------------------------------------------------------------
        stage('Smoke Test') {
            when { expression { !params.SKIP_DEPLOY } }
            steps {
                script {
                    if (env.TARGET == 'kubernetes') {
                        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
                            sh '''
                                kubectl run smoke-${BUILD_NUMBER} -n ${K8S_NAMESPACE} --rm -i --restart=Never \
                                  --image=curlimages/curl -- \
                                  curl -fsS --retry 10 --retry-delay 3 --retry-all-errors http://${APP_NAME}/health
                            '''
                        }
                    } else {
                        sh '''
                            docker run --rm --network lab3-${TARGET_ENV}-net curlimages/curl \
                              -fsS --retry 10 --retry-delay 3 --retry-all-errors http://app:5000/health
                        '''
                    }
                }
            }
        }
    }

    post {
        always {
            // Limpieza: cerrar sesión del registro, borrar imagen de test y workspace
            sh 'docker logout || true'
            sh 'docker image rm ${APP_NAME}:test-${IMAGE_TAG} || true'
            sh 'docker image prune -f || true'
            cleanWs()
        }
        success {
            echo "✅ ${IMAGE_NAME}:${IMAGE_TAG} publicada y desplegada en ${env.TARGET_ENV} (${env.TARGET})"
            // Notificación (fase 3): slackSend / emailext con el resultado
        }
        failure {
            echo "❌ Falló el pipeline en ${env.TARGET_ENV}. Revisar: ${env.BUILD_URL}console"
            // Notificación (fase 3): slackSend(color: 'danger', message: ...)
        }
    }
}
