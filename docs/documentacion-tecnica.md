# Documentación técnica: Pipelines CI/CD para `lab3-cicd-devops`

| | |
|---|---|
| **Actividad** | Laboratorio técnico 3 (evaluativa), fase 1 del proyecto |
| **Autor** | Pedro Martínez |
| **Repositorio** | https://github.com/Pepo1999/lab3-cicd-devops |
| **Imagen** | https://hub.docker.com/r/pepo1999/lab3-cicd-devops |

---

## 1. Introducción y objetivo

Este documento describe el diseño e implementación de dos pipelines para una aplicación web en Python + Flask alojada en GitHub. La imagen resultante está pensada para desplegarse en un clúster de Kubernetes.

- **Integración Continua (CI) con GitHub Actions**: en cada `push` o `pull_request` compila, analiza estáticamente, prueba y valida el empaquetado de la aplicación.
- **Entrega Continua (CD) con Jenkins**: construye una imagen Docker versionada, la escanea, la publica en DockerHub y la despliega en un entorno agnóstico (Docker Compose o Kubernetes) con verificación posterior.

El diseño prepara las fases siguientes del proyecto: el despliegue real en Kubernetes con conectores de seguridad (fase 2) y el monitoreo (fase 3).

## 2. Aplicación

API REST mínima pero realista, construida con el patrón *application factory* de Flask:

| Endpoint | Uso en el ciclo DevOps |
|---|---|
| `/health` | Liveness probe en k8s, `HEALTHCHECK` de Docker y smoke tests |
| `/ready` | Readiness probe en k8s |
| `/api/v1/info` | Expone la versión desplegada (tag de imagen) para trazabilidad |
| `/api/v1/tasks` | Lógica de negocio con validación (GET/POST) para pruebas significativas |

Se sirve con **Gunicorn**, un servidor WSGI de producción, y no con el servidor de desarrollo de Flask.

## 3. Arquitectura del flujo CI/CD

```mermaid
flowchart TB
    Dev[👩‍💻 Desarrollador] -->|git push / PR| Repo[(GitHub)]

    Repo -->|evento push/PR| GHA
    subgraph GHA["GitHub Actions · CI"]
        direction LR
        A1[lint<br/>Ruff] --> A2[test<br/>pytest matriz 3.11-3.13]
        A2 --> A3[docker-build<br/>Buildx + smoke]
        A4[codeql<br/>SAST]
    end
    GHA -->|✅ estado del commit / PR| Repo

    Repo -->|Jenkins job · SCM| JK
    subgraph JK["Jenkins · CD"]
        direction LR
        J1[Checkout] --> J2[Install & Test] --> J3[Build] --> J4[Trivy] --> J5[Push]
        J5 --> J6[Approval<br/>solo prod] --> J7[Deploy] --> J8[Smoke Test]
    end
    J5 --> Hub[(DockerHub)]
    Hub --> J7
    J7 --> T1[Docker Compose]
    J7 --> T2[Kubernetes<br/>namespace lab3-env]
```

**Separación de responsabilidades:** GitHub Actions responde rápido al desarrollador en cada cambio, sin publicar nada. Jenkins controla qué versión llega a cada entorno, con parámetros, aprobaciones y credenciales de infraestructura. Un mismo `Dockerfile` multi-stage es el contrato entre ambos.

## 4. Herramientas seleccionadas y justificación

| Herramienta | Rol | Justificación | Alternativas evaluadas |
|---|---|---|---|
| **GitHub Actions** | CI | Nativo del repositorio: sin infraestructura, triggers por evento, runners gratuitos para repos públicos, estado visible en cada PR y caché integrada | GitLab CI (exige migrar el repo), CircleCI y Travis (servicio externo adicional) |
| **Jenkins** | CD | Estándar on-premise, muy extensible por plugins, pipelines como código (`Jenkinsfile`), aprobaciones manuales (`input`) y gestión centralizada de credenciales de infraestructura (kubeconfig, registry) fuera de GitHub | Argo CD (GitOps, se evaluará en la fase 2 con k8s real), GitHub Actions para CD (concentra credenciales de producción en GitHub) |
| **Docker (multi-stage)** | Empaquetado | Artefacto inmutable y portable; la etapa `test` permite a Jenkins probar sin tener Python instalado; la imagen final no lleva herramientas de build | Buildpacks (menos control sobre la imagen) |
| **DockerHub** | Registro | Lo sugiere el enunciado, es público, se integra fácilmente con `docker login` desde Jenkins y admite access tokens con alcance limitado | GHCR (su ventaja es el `GITHUB_TOKEN`, que solo aplica dentro de Actions; desde Jenkins igual requiere un PAT), Amazon ECR, Harbor |
| **Ruff** | Linter / análisis estático | Un solo binario en Rust, de 10 a 100 veces más rápido que flake8; incluye reglas de pycodestyle, pyflakes, isort, bugbear, pyupgrade y **Bandit (seguridad)** | flake8 + plugins, pylint (más lento) |
| **pytest + pytest-cov** | Pruebas | Estándar de facto en Python; reportes JUnit y XML consumibles por CI; umbral de cobertura del 80 % | unittest (más verboso) |
| **CodeQL** | SAST | Gratuito en repos públicos, resultados en la pestaña *Security* | SonarCloud (requiere cuenta y token externos) |
| **Trivy** | Escaneo de imágenes | Open source (Aqua), rápido, sin servidor, detecta CVE de SO y librerías; se usará con los conectores de seguridad de la fase 2 | Grype, Docker Scout, Snyk |
| **Gunicorn** | Servidor WSGI | Servidor de producción multiproceso | uWSGI, Waitress |
| **Kubernetes / Compose** | Destinos de despliegue | El mismo pipeline despliega en un host con Compose o en un clúster k8s, lo que cumple el requisito de *entorno agnóstico* | Helm (se adoptará cuando haya varios entornos reales) |

## 5. Pipeline CI: `.github/workflows/ci.yml`

### 5.1 Triggers, permisos y concurrencia

```yaml
on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main, develop]
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
```

- La ejecución es **automática** ante cada push y PR, y también manual (`workflow_dispatch`).
- `permissions` aplica **mínimo privilegio** al `GITHUB_TOKEN`. Solo el job de CodeQL eleva a `security-events: write`.
- `concurrency` cancela ejecuciones obsoletas de la misma rama.

### 5.2 Jobs y etapas

| Job | Etapas clave | Depende de |
|---|---|---|
| `lint` | Checkout → Setup Python + caché pip → Instalar dependencias → `ruff check` → `ruff format --check` | — |
| `test` | Checkout → Setup Python (matriz 3.11/3.12/3.13) → Instalar dependencias → `pytest` con cobertura → Resumen en el job → Subir artefactos | `lint` |
| `docker-build` | Checkout → Buildx → Build `runtime` sin push con caché GHA → Smoke test `/health` | `test` |
| `codeql` | Checkout → Init → Analyze | — (paralelo) |

Fragmento de pruebas y artefactos:

```yaml
- name: Ejecutar pruebas con cobertura
  run: |
    mkdir -p test-results
    pytest \
      --junitxml=test-results/junit.xml \
      --cov --cov-report=xml:test-results/coverage.xml --cov-report=term-missing

- name: Subir reportes de pruebas y cobertura
  if: always()
  uses: actions/upload-artifact@v7
  with:
    name: test-reports-py${{ matrix.python-version }}
    path: test-results/
```

Las dependencias entre jobs (`needs`) forman un *quality gate*: si el lint falla no se gastan minutos en pruebas, y si las pruebas fallan no se construye la imagen.

## 6. Pipeline CD: `Jenkinsfile`

### 6.1 Configuración global

```groovy
parameters {
    choice(name: 'DEPLOY_ENV', choices: ['dev', 'qa', 'prod'])
    choice(name: 'DEPLOY_TARGET', choices: ['docker-compose', 'kubernetes'])
    booleanParam(name: 'SKIP_DEPLOY', defaultValue: false)
}
environment {
    DOCKERHUB_USER = 'pepo1999'
    IMAGE_NAME     = "${DOCKERHUB_USER}/${APP_NAME}"
    TRIVY_VERSION  = '0.76.2'
}
// En el stage Checkout: env.TARGET_ENV = params.DEPLOY_ENV ?: 'dev'
// (en el primer build Jenkins aún no exporta los parámetros al shell)
options {
    timeout(time: 30, unit: 'MINUTES')
    buildDiscarder(logRotator(numToKeepStr: '10'))
    timestamps()
    disableConcurrentBuilds()
}
```

### 6.2 Stages y justificación

| # | Stage | Implementación | Justificación |
|---|---|---|---|
| 1 | **Checkout** | `checkout scm`, tag `BUILD_NUMBER-SHA` y copia de parámetros a variables propias (`TARGET_ENV`, `TARGET`) | Tag **inmutable y trazable**: cada imagen se vincula a un commit y a un build. Nunca se despliega `latest` |
| 2 | **Install & Test** | `docker build --target test` | Revalida en el pipeline de entrega sin depender de Python en el agente; prueba exactamente el contexto que se empaqueta |
| 3 | **Build Docker Image** | `docker build --target runtime` con tags `<tag>` y `<env>-latest` | Imagen final liviana y no root; la versión se inyecta como `APP_VERSION` |
| 4 | **Security Scan** | `aquasec/trivy image --severity HIGH,CRITICAL` | *Shift-left security*: nada vulnerable llega al registro. En `prod` usa `--exit-code 1` (bloquea); en dev/qa solo reporta |
| 5 | **Push to Registry** | `withCredentials` + `docker login --password-stdin` + `docker push` | Credenciales fuera del código; el token se pasa por stdin y Jenkins lo enmascara en el log |
| 6 | **Approval** | `input` con timeout de 15 min, solo `prod` | Control de cambios: producción requiere aprobación humana |
| 7 | **Deploy** | Compose: `docker compose up -d` · k8s: `sed` del placeholder → `kubectl apply` → `rollout status` | **Agnóstico**: la misma imagen va a un host o a un clúster según el parámetro. `rollout status` hace fallar el pipeline si el despliegue no queda sano |
| 8 | **Smoke Test** | `curlimages/curl` con reintentos contra `/health` | Verifica que la versión desplegada responde; funciona igual con Jenkins dentro de Docker |
| — | **post** | `always`: logout, borrado de imagen de test, `cleanWs()` · `success`/`failure`: mensajes listos para Slack o email | Agentes limpios y notificación del resultado |

Fragmento del stage de publicación:

```groovy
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
```

Fragmento del despliegue agnóstico:

```groovy
if (env.TARGET == 'kubernetes') {
    withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
        sh '''
            sed "s|IMAGE_PLACEHOLDER|${IMAGE_NAME}:${IMAGE_TAG}|; s|ENV_PLACEHOLDER|${TARGET_ENV}|" \
              k8s/deployment.yaml | kubectl apply -n ${K8S_NAMESPACE} -f -
            kubectl rollout status deployment/${APP_NAME} -n ${K8S_NAMESPACE} --timeout=120s
        '''
    }
} else {
    sh 'IMAGE=${IMAGE_NAME}:${IMAGE_TAG} DEPLOY_ENV=${TARGET_ENV} docker compose -p lab3-${TARGET_ENV} up -d'
}
```

## 7. Dockerfile multi-stage

| Etapa | Contenido | Uso |
|---|---|---|
| `builder` | `python:3.12-slim` + virtualenv con dependencias de producción | Base compartida |
| `test` | builder + dependencias de desarrollo + `ruff check` + `pytest` | `docker build --target test` (Jenkins) |
| `runtime` | `python:3.12-slim` limpio + venv copiado + código | Imagen publicada |

Buenas prácticas aplicadas: usuario **no root con UID numérico 10001** (compatible con `runAsNonRoot`), `HEALTHCHECK`, labels OCI, sin caché de pip, `.dockerignore` que excluye docs, tests de CI y secretos.

## 8. Gestión de secretos y credenciales

| Secreto | Dónde vive | Cómo se usa |
|---|---|---|
| Token de DockerHub | Jenkins Credentials (`dockerhub-credentials`, tipo *Username with password*) | `withCredentials` → `--password-stdin`; enmascarado en logs |
| kubeconfig | Jenkins Credentials (`kubeconfig`, tipo *Secret file*) | Variable `KUBECONFIG` temporal durante el stage |
| `GITHUB_TOKEN` | Automático en Actions | Solo lectura (`contents: read`) |

Principios: no hay secretos en Git (`.gitignore` excluye `.env`, `kubeconfig*` y `*.pem`); se usa un **access token** de DockerHub, revocable y con alcance Read & Write, en lugar de la contraseña; y se aplica mínimo privilegio por job.

## 9. Evidencias

> Capturas reales de las ejecuciones: GitHub Actions (CI) y Jenkins build #6 (CD), con publicación en DockerHub y despliegue en Docker Compose.

**9.1 GitHub Actions: lista de ejecuciones automáticas (push y PR)**
![Captura - GitHub Actions ejecuciones](img/01-gha-runs.png)

**9.2 GitHub Actions: grafo de jobs en verde (lint → test → docker-build, codeql)**
![Captura - GitHub Actions ejecución](img/02-gha-jobs.png)

**9.3 GitHub Actions: detalle del job de pruebas con cobertura y artefactos**
![Captura - GitHub Actions tests y artefactos](img/03-gha-tests.png)

**9.4 GitHub Actions: Pull Request con todos los checks en verde (evento pull_request)**
![Captura - GitHub Actions PR](img/09-gha-pr.png)

**9.5 Jenkins: configuración del pipeline job (Pipeline script from SCM)**
![Captura - Jenkins configuración](img/04-jenkins-config.png)

**9.6 Jenkins: Stage View / Pipeline Graph con todos los stages**
![Captura - Jenkins pipeline](img/05-jenkins-stages.png)

**9.7 Jenkins: stage Push to Registry (`Login Succeeded` y push de los tags `6-b6e8d79` y `dev-latest`)**
![Captura - Jenkins push](img/06-jenkins-console.png)

**9.7.1 Jenkins: stage Security Scan (reporte de Trivy, HIGH/CRITICAL)**
![Captura - Jenkins Trivy](img/06b-jenkins-trivy.png)

**9.7.2 Jenkins: stage Deploy (Docker Compose levanta `lab3-dev-app-1`)**
![Captura - Jenkins deploy](img/06c-jenkins-deploy.png)

**9.8 DockerHub: imagen publicada con tags versionados**
![Captura - DockerHub tags](img/07-dockerhub-tags.png)

**9.9 Aplicación desplegada respondiendo `/api/v1/info`**
![Captura - App desplegada](img/08-app-running.png)

## 10. Preparación para las fases 2 y 3

| Fase | Qué ya queda listo |
|---|---|
| **2: Kubernetes + seguridad** | Manifiestos `k8s/` con probes, requests/limits, `RollingUpdate` sin indisponibilidad, `securityContext` endurecido (non-root, read-only FS, sin capabilities, seccomp); namespace por entorno; Trivy integrado como punto de enganche para conectores (SonarQube, Snyk, OWASP ZAP, firma con Cosign); siguiente paso natural: Helm o Kustomize por entorno, o GitOps con Argo CD |
| **3: Monitoreo** | `/health` y `/ready` ya expuestos; anotaciones `prometheus.io/*` en el pod; logs de Gunicorn a stdout (listos para Loki o EFK); versión expuesta en `/api/v1/info`; bloques `post` listos para notificaciones. Siguiente paso: `prometheus-flask-exporter` en `/metrics` y dashboards en Grafana |

## 11. Conclusiones

- La CI con GitHub Actions automatiza en cada cambio la validación completa: estilo, seguridad estática, pruebas en tres versiones de Python con umbral de cobertura y empaquetado verificado. Así, el feedback llega al desarrollador en minutos.
- La CD con Jenkins separa la entrega de la integración. Los artefactos son inmutables y trazables, la seguridad se revisa antes de publicar, producción requiere aprobación y el despliegue es agnóstico al destino.
- El `Dockerfile` multi-stage es el contrato entre ambos pipelines: lo que se prueba es lo que se publica y se despliega.
- La estructura del repositorio, los manifiestos y los endpoints de salud dejan la base lista para las fases de Kubernetes, seguridad y monitoreo.
