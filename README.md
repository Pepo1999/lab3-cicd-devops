# lab3-cicd-devops

[![CI](https://github.com/Pepo1999/lab3-cicd-devops/actions/workflows/ci.yml/badge.svg)](https://github.com/Pepo1999/lab3-cicd-devops/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20|%203.12%20|%203.13-blue)
![Docker](https://img.shields.io/badge/docker-multi--stage-2496ED)
![Jenkins](https://img.shields.io/badge/CD-Jenkins-D24939)

Aplicación web en **Python + Flask** con dos pipelines:

- **CI** con **GitHub Actions**: lint, pruebas con cobertura, build de imagen y análisis de seguridad en cada `push` y `pull_request`.
- **CD** con **Jenkins**: build, escaneo de seguridad, publicación en **DockerHub** y despliegue agnóstico en **Docker Compose** o **Kubernetes**.

> Proyecto DevOps (ABP). **Fase 1** (tag `fase-1`): estructura de pipelines CI/CD. **Fase 2** (actual): despliegue en Kubernetes con seguridad (SonarQube, Snyk, Trivy, CodeQL) y monitoreo (Prometheus + Grafana con alertas).

## Fase 2: DevSecOps y monitoreo

| Capa | Herramienta | Dónde se integra |
|---|---|---|
| Análisis estático (SAST) | **SonarQube** + quality gate | Stage `SonarQube Analysis` del `Jenkinsfile` |
| Dependencias e imagen (SCA) | **Snyk** | Job `snyk` de `ci.yml` y app.snyk.io (`snyk monitor`) |
| Imagen de contenedor | **Trivy** | Stage `Security Scan` del `Jenkinsfile` |
| SAST GitHub | **CodeQL** | Job `codeql` de `ci.yml` |
| Métricas | **Prometheus** (kube-prometheus-stack) + `/metrics` de la app | `k8s/servicemonitor.yaml`, `monitoring/` |
| Dashboards y alertas | **Grafana** + PrometheusRule | `monitoring/grafana-dashboard-lab3.yaml`, `monitoring/prometheus-rules-lab3.yaml` |
| Orquestación | **Kubernetes** (Docker Desktop) | `k8s/`, stage `Deploy` |

- 🧭 [Guía paso a paso fase 2](docs/fase-2/guia-paso-a-paso.md)
- 📘 [Documentación técnica fase 2](docs/fase-2/documentacion-tecnica.md)
- 🛡️ [Informe de seguridad](docs/fase-2/informe-seguridad.md)

| URL local | Servicio |
|---|---|
| http://localhost:30080 | App en Kubernetes (namespace `lab3-dev`) |
| http://localhost:30030 | Grafana |
| http://localhost:30090 | Prometheus |
| http://localhost:9000 | SonarQube |
| http://localhost:8080 | Jenkins |

---

## Flujo CI/CD

```mermaid
flowchart LR
    Dev[Desarrollador] -->|push / PR| GH[(GitHub<br/>lab3-cicd-devops)]

    subgraph CI["CI · GitHub Actions"]
        direction LR
        L[Lint<br/>Ruff] --> T[Tests + cobertura<br/>Py 3.11 · 3.12 · 3.13]
        T --> B[Docker build<br/>+ smoke test]
        Q[CodeQL<br/>SAST]
    end

    subgraph CD["CD · Jenkins"]
        direction LR
        C1[Checkout] --> C2[Install & Test] --> C3[Build image]
        C3 --> C4[Security Scan<br/>Trivy] --> C5[Push<br/>DockerHub]
        C5 --> C6{prod?}
        C6 -->|sí| C7[Aprobación manual]
        C6 -->|no| C8[Deploy]
        C7 --> C8 --> C9[Smoke Test]
    end

    GH --> CI
    GH -->|Jenkins job| CD
    C5 --> DH[(DockerHub<br/>pepo1999/lab3-cicd-devops)]
    C8 --> ENV[Docker Compose<br/>o Kubernetes]
```

## Estructura del repositorio

```
lab3-cicd-devops/
├── .github/workflows/ci.yml   # Pipeline CI (GitHub Actions)
├── Jenkinsfile                # Pipeline CD (Jenkins)
├── Dockerfile                 # Imagen multi-stage: builder · test · runtime
├── docker-compose.yml         # Despliegue con Compose (target agnóstico)
├── k8s/                       # Manifiestos de Kubernetes
│   ├── deployment.yaml
│   ├── service.yaml           #   NodePort 30080
│   └── servicemonitor.yaml    #   scraping de /metrics por Prometheus
├── monitoring/                # Prometheus + Grafana (Helm values, dashboard, alertas)
├── scripts/                   # instalar-monitoreo.sh, generar-trafico.sh
├── sonar-project.properties   # Configuración de SonarQube
├── jenkins/                   # Jenkins + SonarQube locales en Docker
│   ├── Dockerfile
│   └── docker-compose.yml
├── src/                       # Código fuente
│   ├── app/__init__.py        #   application factory
│   ├── app/routes.py          #   endpoints
│   └── wsgi.py                #   entrypoint Gunicorn
├── tests/test_app.py          # Pruebas unitarias (pytest)
├── docs/
│   ├── documentacion-tecnica.md
│   ├── guia-paso-a-paso.md
│   └── img/                   # Capturas de evidencia
├── pyproject.toml             # Config de pytest, cobertura y Ruff
├── requirements.txt           # Dependencias de producción
└── requirements-dev.txt       # Dependencias de desarrollo
```

## Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/` | Mensaje de bienvenida y lista de rutas |
| GET | `/health` | Liveness probe |
| GET | `/ready` | Readiness probe |
| GET | `/api/v1/info` | Nombre, versión (tag de imagen) y entorno |
| GET | `/api/v1/tasks` | Lista las tareas en memoria |
| GET | `/metrics` | Métricas Prometheus (HTTP, latencia, `app_info`, `app_tasks_created_total`) |
| POST | `/api/v1/tasks` | Crea una tarea: `{"title": "..."}` |

## Ejecución local

**Con Python**

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
ruff check .                       # análisis estático
pytest --cov                       # pruebas + cobertura
python src/wsgi.py                 # http://localhost:5000
```

**Con Docker**

```bash
docker build -t lab3-cicd-devops:local .
docker run --rm -p 5000:5000 lab3-cicd-devops:local
curl http://localhost:5000/health
```

## Pipeline CI (GitHub Actions)

Archivo: [`.github/workflows/ci.yml`](.github/workflows/ci.yml). Se dispara con `push` y `pull_request` sobre `main` y `develop`, y también manualmente.

| Job | Qué hace | Por qué |
|---|---|---|
| **lint** | Checkout, setup de Python con caché de pip, instalación de dependencias, `ruff check` y `ruff format --check` | Detecta errores, malas prácticas y problemas de seguridad (reglas Bandit) antes de probar |
| **test** | `pytest` con cobertura en Python 3.11, 3.12 y 3.13; sube JUnit y cobertura como artefactos | Valida el comportamiento y asegura compatibilidad; falla si la cobertura baja del 80 % |
| **docker-build** | Build de la imagen con Buildx (sin push) y smoke test a `/health` | Garantiza que el `Dockerfile` construye y que el contenedor arranca |
| **codeql** | Análisis SAST de GitHub | Hallazgos de seguridad visibles en la pestaña *Security* |

Extras: `concurrency` cancela ejecuciones obsoletas, `permissions: contents: read` aplica mínimo privilegio y la caché de capas (`type=gha`) acelera los builds.

## Pipeline CD (Jenkins)

Archivo: [`Jenkinsfile`](Jenkinsfile). Pipeline declarativo con parámetros `DEPLOY_ENV` (dev, qa, prod), `DEPLOY_TARGET` (docker-compose, kubernetes) y `SKIP_DEPLOY`.

| # | Stage | Propósito |
|---|---|---|
| 1 | **Checkout** | Clona el repositorio y genera el tag inmutable `BUILD_NUMBER-SHA` |
| 2 | **Install & Test** | Revalida lint y pruebas con `docker build --target test` |
| 3 | **Build Docker Image** | Construye la imagen `runtime` con tags `<build>-<sha>` y `<env>-latest` |
| 4 | **Security Scan** | Trivy busca CVE HIGH/CRITICAL; en prod bloquea el pipeline |
| 5 | **Push to Registry** | `docker login` con `withCredentials` y push a DockerHub |
| 6 | **Approval** | Aprobación manual, solo para `prod` |
| 7 | **Deploy** | Docker Compose o `kubectl apply` + `rollout status` en Kubernetes |
| 8 | **Smoke Test** | `curl` a `/health` desde la misma red del despliegue |
| — | **post** | `always`: logout y limpieza · `success`/`failure`: notificación |

## Secretos

No hay secretos en el repositorio:

- **Jenkins → Credentials**: `dockerhub-credentials` (usuario + access token) y `kubeconfig` (archivo secreto).
- **GitHub Actions**: el CI no publica, así que no necesita secretos. El token automático tiene solo permisos de lectura.

## Documentación

- 📘 [Documentación técnica](docs/documentacion-tecnica.md)
- 🧭 [Guía paso a paso (configuración y evidencias)](docs/guia-paso-a-paso.md)

## Autor

**Pedro Martínez** · GitHub [@Pepo1999](https://github.com/Pepo1999)
