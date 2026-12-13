# Documentación técnica (fase 2): pipeline CI/CD con seguridad y monitoreo

| | |
|---|---|
| **Actividad** | Actividad 1: Laboratorio técnico (evaluativa). Segundo entregable del proyecto |
| **Autor** | Pedro Javier Martínez Daza |
| **Repositorio** | https://github.com/Pepo1999/lab3-cicd-devops (fase 1 en el tag `fase-1`) |
| **Imagen** | https://hub.docker.com/r/pepo1999/lab3-cicd-devops |
| **Fecha** | Diciembre de 2026 |

---

## 1. Introducción y objetivo

En la fase 1 se construyó la estructura de los pipelines: CI con GitHub Actions y CD con Jenkins hacia DockerHub y Docker Compose. Esta fase convierte esa estructura en un **flujo DevSecOps completo**, con tres capacidades nuevas:

1. **Despliegue real en Kubernetes** (Docker Desktop, kubeadm) con manifiestos endurecidos.
2. **Seguridad integrada en el pipeline**: SonarQube (SAST y Quality Gate) en Jenkins, Snyk (SCA y contenedor) en GitHub Actions, más Trivy y CodeQL.
3. **Monitoreo**: la app expone métricas Prometheus; Prometheus las recolecta con un `ServiceMonitor`; Grafana las muestra en un dashboard como código, con **6 alertas** definidas en una `PrometheusRule`.

El objetivo es que cada cambio de código atraviese automáticamente las validaciones de calidad, seguridad y despliegue, y que su comportamiento en ejecución sea **observable** y genere alertas ante fallos.

## 2. Arquitectura de la solución

![Arquitectura CI/CD fase 2](img/arquitectura-fase2.png)

| Capa | Componentes |
|---|---|
| Código y CI | GitHub, GitHub Actions (lint, tests, Docker, **Snyk**, kubeconform, CodeQL) |
| CD | Jenkins en Docker, **SonarQube** en Docker (red `cicd-net`), Trivy y DockerHub |
| Ejecución | Kubernetes de Docker Desktop: namespace `lab3-dev`, Deployment de 2 réplicas y Service NodePort 30080 |
| Observabilidad | kube-prometheus-stack (Helm) en el namespace `monitoring`: Prometheus (NodePort 30090), Grafana (NodePort 30030), Alertmanager, kube-state-metrics y node-exporter |

## 3. Pipeline CI: GitHub Actions (`.github/workflows/ci.yml`)

Se ejecuta automáticamente en cada `push` y `pull_request` sobre `main` y `develop`.

| Job | Etapas | Rol |
|---|---|---|
| `lint` | Ruff check (con reglas Bandit) y Ruff format | Calidad y seguridad estática rápida |
| `test` (matriz 3.11/3.12/3.13) | pytest, cobertura ≥ 80 % y artefactos JUnit/XML | Validación funcional |
| `docker-build` | Buildx con caché GHA, smoke test de `/health` y `/metrics` | El empaquetado y la instrumentación funcionan |
| **`snyk`** | `snyk test` (dependencias, **bloquea con HIGH+**), `snyk container test`, `snyk monitor`, SARIF a *Security* | SCA y seguridad de la imagen |
| **`k8s-validate`** | `kubeconform -strict` sobre `k8s/` y `monitoring/` | Manifiestos válidos antes de desplegar |
| `codeql` | Análisis SAST de GitHub | Seguridad del código |

**Ejecución real (#9):** 8 jobs en verde en **1 min 56 s**; Snyk analizó 10 dependencias con 0 vulnerabilidades.

![CI fase 2](img/10-gha-pipeline.png)

## 4. Pipeline CD: Jenkins (`Jenkinsfile`)

Pipeline declarativo con los parámetros `DEPLOY_ENV` (dev/qa/prod), `DEPLOY_TARGET` (**kubernetes**/docker-compose) y `SKIP_DEPLOY`.

| # | Stage | Implementación | Novedad en la fase 2 |
|---|---|---|---|
| 1 | Checkout | `checkout scm`, tag `BUILD-SHA`, NodePort por entorno | NodePort 30080/30081/30082 |
| 2 | Install & Test | `docker build --target test` y extracción de `coverage.xml` | Cobertura para SonarQube |
| 3 | **SonarQube Analysis** | `sonar-scanner-cli` en contenedor, `withCredentials`, `qualitygate.wait=true` | **Nuevo**: falla si no pasa el Quality Gate |
| 4 | Build Docker Image | Imagen `runtime` con parches de seguridad | Remediación de CVE |
| 5 | Security Scan | Trivy HIGH/CRITICAL (bloquea en prod) | — |
| 6 | Push to Registry | DockerHub con `withCredentials` | — |
| 7 | Approval | `input` solo para prod | — |
| 8 | Deploy | `kubectl apply` de Deployment, Service y **ServiceMonitor**, y `rollout status` | **Kubernetes real** con monitoreo |
| 9 | Smoke Test | Pod `curl` efímero contra `/health` y `/metrics` | Verifica la instrumentación |

**Ejecución real (#11):** todos los stages en verde en unos 2 minutos. SonarQube tardó 27 s, Trivy 33 s y el Deploy 8 s.

![CD fase 2](img/12-jenkins-stages.png)

```groovy
stage('SonarQube Analysis') {
    steps {
        withCredentials([string(credentialsId: 'sonarqube-token', variable: 'SONAR_TOKEN')]) {
            sh '''
                docker run --rm --user root --network ${CICD_NETWORK} \
                  --volumes-from ${JENKINS_CTR} -w "$WORKSPACE" -e SONAR_TOKEN \
                  sonarsource/sonar-scanner-cli:latest \
                  -Dsonar.host.url=${SONAR_HOST} -Dsonar.projectVersion=${IMAGE_TAG} \
                  -Dsonar.qualitygate.wait=true -Dsonar.qualitygate.timeout=300
            '''
        }
    }
}
```

Despliegue verificado:

```
$ kubectl get pods,svc -n lab3-dev
pod/lab3-cicd-devops-5678bd97b-9vcfw   1/1   Running
pod/lab3-cicd-devops-5678bd97b-v9sk7   1/1   Running
service/lab3-cicd-devops   NodePort   10.102.88.187   80:30080/TCP

$ curl http://localhost:30080/api/v1/info
{"environment":"dev","name":"lab3-cicd-devops","version":"11-d200b0d"}
```

## 5. Herramientas utilizadas y justificación

| Herramienta | Función | Por qué se eligió | Alternativas |
|---|---|---|---|
| **SonarQube Community** | SAST, calidad, cobertura, duplicación y Quality Gate | Estándar de la industria; corre local en Docker sin coste; el Quality Gate convierte la calidad en un **criterio de bloqueo** objetivo | SonarCloud (requiere organización pública), Semgrep |
| **Snyk** | SCA de dependencias y escaneo de imagen | Base de vulnerabilidades curada, salida SARIF nativa para GitHub y `snyk monitor` para alertas continuas; plan gratuito suficiente | Dependabot, OWASP Dependency-Check, Grype |
| **Trivy** | Escaneo de imagen en el CD | Rápido, sin servidor, detecta CVE de SO y librerías; segunda opinión independiente de Snyk | Grype, Docker Scout |
| **CodeQL** | SAST semántico | Nativo de GitHub, gratuito en repos públicos | Semgrep |
| **Prometheus** (kube-prometheus-stack) | Recolección de métricas | Estándar CNCF para Kubernetes; el Operator permite declarar *qué* monitorear (`ServiceMonitor`) y *cuándo* alertar (`PrometheusRule`) como código | Datadog o New Relic (SaaS de pago), VictoriaMetrics |
| **Grafana** | Dashboards y alertas | Visualización estándar; el sidecar carga dashboards desde ConfigMaps (**dashboards como código**) | Kibana, Chronograf |
| **prometheus-flask-exporter** | Instrumentación de la app | Métricas RED (rate, errors, duration) de Flask en pocas líneas | OpenTelemetry SDK |
| **Helm** | Instalación del stack de monitoreo | Un solo comando y un `values.yaml` versionado y reutilizable | Manifiestos manuales, Kustomize |
| **Kubernetes (Docker Desktop)** | Orquestación | Clúster real de 1 nodo sin coste de nube; NodePorts accesibles en `localhost` | kind, minikube, AKS/EKS/GKE |

## 6. Integración de la seguridad

| Capa | Herramienta | Momento | Criterio de bloqueo |
|---|---|---|---|
| Código | Ruff (Bandit) | Cada push (CI) | Cualquier regla `S` |
| Código | SonarQube | CD, antes de construir | Quality Gate *Sonar way* |
| Código | CodeQL | Cada push (CI) | Alertas en *Security* |
| Dependencias | Snyk | Cada push (CI) | Vulnerabilidad HIGH o CRITICAL |
| Imagen | Snyk Container | Cada push (CI) | Informativo |
| Imagen | Trivy | CD, antes de publicar | HIGH o CRITICAL en `prod` |
| Despliegue | securityContext y Approval | CD | Aprobación manual en `prod` |

**Resultados:** Quality Gate **Passed** (98.4 % de cobertura, 0 % de duplicación, 2 *security hotspots* analizados) y Snyk con **0 vulnerabilidades**. El detalle, la evaluación de riesgo y las recomendaciones están en el **[Informe de seguridad](informe-seguridad.md)**.

![SonarQube](img/14-sonarqube-overview.png)

## 7. Monitoreo y alertas

### 7.1 Instrumentación de la aplicación

`src/app/metrics.py` expone `/metrics` con:

| Métrica | Tipo | Uso |
|---|---|---|
| `flask_http_request_total{method,status}` | Counter | Tráfico y tasa de errores |
| `flask_http_request_duration_seconds_bucket{endpoint,...}` | Histogram | Latencia p50/p95/p99 |
| `app_info{version,environment}` | Gauge | Versión desplegada (trazabilidad) |
| `app_tasks_created_total` | Counter | Métrica de negocio |

Gunicorn corre con 1 proceso y 4 hilos, para que las métricas en memoria representen todo el tráfico del pod. La escala horizontal se hace con réplicas.

### 7.2 Recolección

`k8s/servicemonitor.yaml` indica a Prometheus que recolecte `/metrics` cada 15 s. Las métricas de CPU y memoria vienen de cAdvisor (kubelet) y el estado de los pods de kube-state-metrics.

![Prometheus targets](img/18-prometheus-targets.png)

### 7.3 Dashboard

`monitoring/grafana-dashboard-lab3.yaml` contiene **18 paneles** en 4 filas: estado del despliegue (pods, réplicas, targets, reinicios, versión), recursos (CPU y memoria por pod frente al límite), tráfico (req/s por código, latencias, errores 5xx/4xx, tareas creadas, peticiones por endpoint) y la fase de cada pod.

![Dashboard Grafana](img/16-grafana-dashboard.png)

### 7.4 Alertas (`monitoring/prometheus-rules-lab3.yaml`)

| Alerta | Condición | Severidad |
|---|---|---|
| Lab3AppDown | Ningún target de la app UP durante 1 min | critical |
| Lab3TargetMissing | No existen targets de la app durante 2 min | critical |
| Lab3HighErrorRate | Errores 5xx > 5 % durante 5 min | warning |
| Lab3HighLatencyP95 | p95 > 500 ms durante 5 min | warning |
| Lab3PodRestarting | Más de 2 reinicios en 10 min | warning |
| Lab3HighMemory | Memoria > 80 % del límite durante 5 min | warning |

**Prueba:** al escalar el Deployment a 0 réplicas, `Lab3TargetMissing` pasó a **Firing** en Grafana mientras las demás seguían en *Normal*. Al restaurar las 2 réplicas, volvió a *Normal*.

![Alerta Firing](img/19-grafana-alerta.png)

## 8. Problemas encontrados y soluciones

| Problema | Causa | Solución |
|---|---|---|
| Helm agotó el tiempo de espera instalando el stack | Descarga lenta de imágenes (Grafana tardó unos 10 min) | Esperar a que los pods terminen y reejecutar el script, que es idempotente (`helm upgrade --install`) |
| Jenkins no conectaba con Kubernetes (`127.0.0.1:6443 refused`) | Dentro del contenedor, `127.0.0.1` es el propio contenedor | kubeconfig exclusivo para Jenkins apuntando a `kubernetes.docker.internal` y `extra_hosts: host-gateway` |
| `Could not find credentials 'sonarqube-token'` | Las credenciales se crearon en el almacén **del usuario**, no en **System** | Recrearlas en *System → Global*; se verificó con `credentials.xml` |
| SonarQube `401 Unauthorized` | Token copiado incorrectamente | Token nuevo validado con `/api/authentication/validate` antes de guardarlo |
| Dashboard *Failed to fetch* | El UID de la fuente de datos no coincidía | Variable `$datasource` de tipo Prometheus (dashboard portable) |
| CPU y memoria sin series por pod | cAdvisor en Docker Desktop no etiqueta `container` | Consultas a nivel de pod (`container=""`) |

## 9. Reflexión sobre eficiencia operativa

**Del "funciona en mi máquina" a un flujo reproducible.** Antes de este laboratorio, validar un cambio implicaba ejecutar pruebas a mano, construir la imagen, revisar dependencias y desplegar, con decenas de pasos manuales propensos a error. Hoy, un `git push` dispara 8 jobs de CI en menos de 2 minutos, y un clic en Jenkins entrega una versión probada, analizada, escaneada, publicada, desplegada en Kubernetes y verificada en unos 2 minutos. Esa reducción del **lead time for changes**, una de las cuatro métricas DORA, es la ganancia de eficiencia más visible.

**Shift-left de la seguridad.** Mover SonarQube, Snyk y Trivy al pipeline hace que los problemas se detecten **minutos** después de escribir el código, no en una auditoría semanas después. Los Quality Gates son criterios **objetivos y automáticos**: no dependen de que alguien recuerde revisar. El ejemplo concreto es la fase 1: Trivy detectó 8 CVE HIGH con corrección disponible y se resolvieron con 4 líneas en el `Dockerfile`, con un coste casi nulo porque se detectaron temprano.

**Observabilidad para reducir el MTTR.** Sin monitoreo, un pod caído se descubre cuando un usuario se queja. Con las alertas, `Lab3TargetMissing` se activó a los 2 minutos de la caída. Las métricas RED (tasa, errores, duración) y la versión desplegada en el dashboard permiten responder en segundos *qué falla*, *desde cuándo* y *con qué versión*. Esto reduce el **tiempo medio de detección y de recuperación (MTTR)**, otra métrica DORA.

**Todo como código y reutilizable.** Pipelines, manifiestos, dashboard, alertas y la configuración de Helm viven en Git. Un entorno nuevo (qa o prod) se crea cambiando un parámetro, y cualquier cambio queda versionado y revisable en un PR. La reutilización reduce el trabajo repetitivo y los errores de configuración manual.

**Costes y compromisos.** La automatización tiene un precio: el stack local consume unos 7 a 8 GB de RAM, la configuración inicial fue la parte más costosa (credenciales, redes entre contenedores, almacenes de Jenkins) y los análisis agregan unos 60 s por ejecución del CD. La sección 8 muestra que la mayoría de los problemas fueron de **integración entre herramientas**, no de las herramientas en sí. Esa es una lección importante: en DevOps, el valor y la complejidad están en las interfaces. Aun así, el coste es único y se amortiza en cada ejecución posterior.

**Proyección.** La misma base (pipeline como código, quality gates, métricas y alertas) es la que requieren **MLOps** y **XOps**. Un modelo de machine learning necesitaría validar datos y modelo en lugar de solo código, versionar artefactos de entrenamiento y monitorear *drift* además de latencia. Los siguientes pasos naturales son GitOps con Argo CD, Helm o Kustomize por entorno, firma de imágenes con Cosign y alertas enviadas a Slack o Teams desde Alertmanager.

## 10. Conclusiones

- El pipeline CI/CD es **completo, funcional y automatizado**: GitHub Actions valida cada cambio (8 jobs) y Jenkins entrega en Kubernetes con 9 stages y 2 *quality gates* de seguridad.
- SonarQube y Snyk están **integrados con criterios de bloqueo**. Sus resultados (Quality Gate Passed y 0 vulnerabilidades en dependencias) y los 2 hallazgos analizados se documentan en el informe de seguridad con recomendaciones priorizadas.
- Prometheus y Grafana ofrecen un **dashboard activo** con CPU, memoria, estado de pods y métricas de la aplicación, y **6 alertas** como código, con una de ellas probada en vivo.
- La solución queda versionada y reproducible, lista para la fase 3 del proyecto.

## Anexo A: Evidencias adicionales

**Snyk en GitHub Actions: 0 vulnerabilidades**
![Snyk](img/11-gha-snyk.png)

**Jenkins: Quality Gate PASSED**
![Sonar log](img/13-jenkins-sonar-log.png)

**SonarQube: hallazgos de seguridad**
![Sonar issues](img/15-sonarqube-issues.png)

## Anexo B: Cómo reproducir

Ver la [Guía paso a paso de la fase 2](guia-paso-a-paso.md).
