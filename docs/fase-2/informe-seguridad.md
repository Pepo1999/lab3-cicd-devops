# Informe de seguridad: lab3-cicd-devops (fase 2)

| | |
|---|---|
| **Proyecto** | https://github.com/Pepo1999/lab3-cicd-devops |
| **Versión analizada** | `11-d200b0d` (commit `d200b0d`, build Jenkins #11, CI GitHub Actions #9) |
| **Herramientas** | SonarQube Community Build 26.12, Snyk CLI, Trivy 0.76.2, GitHub CodeQL |
| **Autor** | Pedro Javier Martínez Daza |
| **Fecha** | Diciembre de 2026 |

---

## 1. Resumen ejecutivo

| Herramienta | Tipo de análisis | Dónde corre | Resultado |
|---|---|---|---|
| **SonarQube** | SAST, calidad, cobertura y duplicación | Jenkins, stage `SonarQube Analysis` | **Quality Gate: PASSED**. 2 hallazgos de seguridad (1 Blocker, 1 High), 0 de fiabilidad, 0 de mantenibilidad. Cobertura 98.4 %, duplicación 0.0 % |
| **Snyk Open Source** | SCA: dependencias Python | GitHub Actions, job `snyk` | **0 vulnerabilidades** en 10 dependencias analizadas |
| **Snyk Container** | Vulnerabilidades de la imagen Docker | GitHub Actions, job `snyk` | Reporte SARIF publicado en *Security* y artefacto `snyk-reports` (no bloqueante) |
| **Trivy** | Vulnerabilidades de la imagen (SO y librerías) | Jenkins, stage `Security Scan` | Fase 1: 8 HIGH con corrección disponible. Fase 2: remediación aplicada en el `Dockerfile` |
| **CodeQL** | SAST de GitHub | GitHub Actions, job `codeql` | Sin alertas que bloqueen el pipeline |

**Conclusión:** el riesgo residual es **bajo**. Ninguno de los dos hallazgos de SonarQube es explotable en la configuración actual. Ambos tienen recomendaciones concretas, priorizadas en la sección 6.

---

## 2. SonarQube: análisis estático

### 2.1 Métricas del proyecto

| Métrica | Valor |
|---|---|
| Líneas de código | 88 |
| Quality Gate (*Sonar way*) | ✅ **Passed**: todas las condiciones cumplidas |
| Issues abiertos | 2 (ambos de la categoría Security) |
| Fiabilidad / Mantenibilidad | 0 / 0 |
| Cobertura de pruebas | **98.4 %** (reporte `coverage.xml` de pytest-cov) |
| Duplicación | **0.0 %** |
| Esfuerzo estimado de corrección | 10 minutos |

![SonarQube Overview](img/14-sonarqube-overview.png)

### 2.2 Hallazgos

![SonarQube Issues](img/15-sonarqube-issues.png)

#### Hallazgo S-01: *Avoid binding the application to all network interfaces*

| Campo | Detalle |
|---|---|
| Severidad Sonar | **Blocker** (Security) |
| Archivo | `src/wsgi.py`, línea 8: `app.run(host="0.0.0.0", ...)` |
| Categoría | CWE-200 / mínimo privilegio en red |
| Descripción | El servidor de desarrollo de Flask escucha en todas las interfaces, así que cualquier equipo de la misma red podría acceder a la app |
| Explotabilidad actual | **Baja.** Ese bloque solo se ejecuta con `python src/wsgi.py` (desarrollo local). En contenedor y en Kubernetes la app la sirve **Gunicorn**, y escuchar en `0.0.0.0` es **necesario** para que el Service enrute tráfico al pod. La exposición real la controla Kubernetes (Service NodePort solo accesible en `localhost` en Docker Desktop) |
| Recomendación | 1) Leer el host de una variable de entorno con valor seguro por defecto: `host=os.getenv("HOST", "127.0.0.1")`, y definir `HOST=0.0.0.0` solo en el contenedor. 2) Marcar el *hotspot* como **Safe** en SonarQube con la justificación anterior. 3) En producción, añadir `NetworkPolicy` para limitar el tráfico entrante al pod |
| Prioridad | Media: corrección de 5 minutos |

#### Hallazgo S-02: *Make sure disabling CSRF protection is safe here*

| Campo | Detalle |
|---|---|
| Severidad Sonar | **High** (Security) |
| Archivo | `src/app/__init__.py`, línea 13: `app = Flask(__name__)` |
| Categoría | CWE-352: Cross-Site Request Forgery |
| Descripción | Flask no trae protección CSRF por defecto. Un sitio malicioso podría hacer que el navegador de un usuario autenticado envíe un `POST` no deseado |
| Explotabilidad actual | **Muy baja.** La app es una **API JSON sin sesiones, sin cookies y sin autenticación**: no hay credenciales de navegador que un atacante pueda reutilizar. Además, `POST /api/v1/tasks` espera `Content-Type: application/json`, que un formulario HTML entre sitios no puede enviar sin una petición *preflight* de CORS |
| Recomendación | 1) Mientras la API sea stateless, documentar la decisión y marcar el hallazgo como **Safe**. 2) Si se añaden sesiones, cookies o formularios: activar `CSRFProtect` de **Flask-WTF**, usar cookies `SameSite=Strict; Secure; HttpOnly` y exigir autenticación por token en cabecera (`Authorization: Bearer`). 3) Rechazar explícitamente las peticiones que no sean `application/json` |
| Prioridad | Baja hoy; **alta** en cuanto exista autenticación |

### 2.3 Integración en el pipeline

El stage `SonarQube Analysis` del `Jenkinsfile` ejecuta `sonar-scanner` en un contenedor dentro de la red `cicd-net`, con el token inyectado mediante `withCredentials` y `-Dsonar.qualitygate.wait=true`. Si el Quality Gate falla, **el pipeline se detiene** y la imagen no se construye ni se publica.

![Jenkins - Quality Gate PASSED](img/13-jenkins-sonar-log.png)

---

## 3. Snyk: dependencias y contenedor

### 3.1 Dependencias Python (SCA)

```
Testing  (requirements.txt) ...
Tested 10 dependencies for known issues, found 0 issues, 0 vulnerable paths.
Open Security issues: 0
```

Paquetes analizados (directos y transitivos): Flask 3.1.3, gunicorn 27.0.1, prometheus-client 0.26.0, prometheus-flask-exporter 0.23.2, Werkzeug, Jinja2, MarkupSafe, itsdangerous, click y blinker.

![Snyk en GitHub Actions](img/11-gha-snyk.png)

**Política aplicada:** `--severity-threshold=high`. El job **falla** si aparece una vulnerabilidad HIGH o CRITICAL en dependencias, así que ninguna llega a `main`. Los resultados se publican en formato **SARIF** en la pestaña *Security → Code scanning* de GitHub, y en `main` se ejecuta `snyk monitor`, que deja un snapshot en app.snyk.io para recibir alertas de nuevas CVE sin necesidad de un nuevo commit.

### 3.2 Imagen de contenedor

`snyk container test` analiza la imagen `runtime` con el `Dockerfile` como contexto. Es **no bloqueante** (`continue-on-error`), porque los hallazgos del sistema operativo base dependen del proveedor de la imagen. Se gestionan con la remediación de la sección 4 y su reporte se conserva como artefacto `snyk-reports`.

---

## 4. Trivy: escaneo de imagen en el CD

En la fase 1, Trivy reportó sobre `pepo1999/lab3-cicd-devops:6-b6e8d79`:

| Paquete | CVE | Severidad | Versión instalada | Versión corregida |
|---|---|---|---|---|
| libssl3t64 / openssl / openssl-provider-legacy | CVE-2026-107494 (DoS en QUIC) | HIGH | 3.5.9-1~deb13u1 | 3.5.10-1~deb13u1 |
| libssl3t64 / openssl / openssl-provider-legacy | CVE-2026-124709 (fuga de memoria en QUIC) | HIGH | 3.5.9-1~deb13u1 | 3.5.10-1~deb13u1 |
| libzstd1 | CVE-2026-124851 (divulgación de información) | HIGH | 1.5.7+dfsg-1 | 1.5.7+dfsg-1+deb13u1 |
| setuptools | CVE-2025-47273 (path traversal) | HIGH | 70.3.0 | 78.1.1 |

**Remediación aplicada en la fase 2** (etapa `runtime` del `Dockerfile`):

```dockerfile
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir --upgrade pip "setuptools>=78.1.1"
```

Todos los hallazgos eran de tipo *fixed*: tenían versión corregida disponible. Por eso se resuelven actualizando los paquetes del sistema y setuptools durante el build. **Política del stage:** en `dev` y `qa` Trivy solo reporta; en `prod` usa `--exit-code 1` y **bloquea** el despliegue si hay vulnerabilidades HIGH o CRITICAL con corrección disponible (`--ignore-unfixed`).

---

## 5. Controles de seguridad adicionales ya implementados

| Control | Implementación |
|---|---|
| Gestión de secretos | Tokens de DockerHub y SonarQube y el kubeconfig viven en **Jenkins Credentials**; `SNYK_TOKEN` en **GitHub Secrets**. Ningún secreto está en el repositorio (`.gitignore` excluye `.env`, `kubeconfig*` y `*.pem`) |
| Mínimo privilegio en CI | `permissions: contents: read` global; solo los jobs `snyk` y `codeql` elevan a `security-events: write` |
| Contenedor endurecido | Usuario no root (UID 10001), imagen `slim` multi-stage sin herramientas de build, `HEALTHCHECK` |
| Pod endurecido | `runAsNonRoot`, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, perfil `seccomp: RuntimeDefault`, límites de CPU y memoria |
| Puerta manual | Stage `Approval` obligatorio para `prod` |
| Lint de seguridad | Ruff con reglas **Bandit** (`S`) en cada push |
| Trazabilidad | Imágenes inmutables con tag `BUILD-SHA`; `/api/v1/info` y la métrica `app_info` exponen la versión desplegada |

---

## 6. Plan de remediación y recomendaciones

| # | Recomendación | Hallazgo | Prioridad | Esfuerzo |
|---|---|---|---|---|
| 1 | Host configurable por variable de entorno (`HOST`, por defecto `127.0.0.1`) en `wsgi.py`, y marcar S-01 como *Safe* | S-01 | Media | 5 min |
| 2 | Documentar la API como stateless y marcar S-02 como *Safe*; activar Flask-WTF `CSRFProtect` y cookies `SameSite` al añadir autenticación | S-02 | Baja (alta con auth) | 5 min / 1 h |
| 3 | Fijar la imagen base por **digest** (`python:3.12-slim@sha256:...`) y actualizarla con **Dependabot/Renovate** | Trivy | Media | 30 min |
| 4 | Firmar las imágenes con **Cosign** y generar **SBOM** (`syft`/`docker sbom`) en el pipeline | Cadena de suministro | Media | 2 h |
| 5 | Reemplazar la base H2 de SonarQube por **PostgreSQL** (H2 es solo para evaluación) | Infraestructura | Media | 1 h |
| 6 | Añadir **NetworkPolicy** que permita solo tráfico del Ingress y de Prometheus hacia el pod | Red k8s | Media | 1 h |
| 7 | Rotar la contraseña de administrador de Grafana y gestionarla con un Secret externo (Sealed Secrets o External Secrets) | Monitoreo | Media | 30 min |
| 8 | Activar **Dependabot alerts** y *secret scanning* en GitHub | Repositorio | Baja | 5 min |
| 9 | Escaneo **DAST** (OWASP ZAP baseline) contra el entorno `dev` tras el despliegue | Aplicación en ejecución | Baja | 2 h |

---

## 7. Conclusión

El pipeline aplica seguridad en **cuatro capas**: código (SonarQube, CodeQL, Ruff/Bandit), dependencias (Snyk), imagen (Trivy, Snyk Container) y despliegue (securityContext y aprobación manual). Cada capa tiene un **criterio de bloqueo** explícito: el Quality Gate, el umbral HIGH de Snyk en dependencias y Trivy en producción. Así, un problema detectado detiene la entrega antes de llegar al clúster. Los dos hallazgos abiertos están analizados y su riesgo es bajo en el contexto actual. El plan de la sección 6 ordena las mejoras para las siguientes iteraciones.
