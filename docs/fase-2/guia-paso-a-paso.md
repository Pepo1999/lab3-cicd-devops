# Fase 2: guía paso a paso (seguridad + monitoreo + Kubernetes)

Sigue los pasos en orden. Toma las capturas marcadas con 📸 y pégalas en el chat para guardarlas en `docs/fase-2/img/`.

**Requisitos:** Docker Desktop, Git Bash y equipo de 16 GB (ver paso 2).

---

## Paso 0: Preservar la entrega de la fase 1

```bash
cd ~/Documents/lab3-cicd-devops
git add docs/documentacion-tecnica.pdf
git commit -m "docs: documentación fase 1 en PDF"
git tag -a fase-1 -m "Entrega laboratorio 3 - fase 1" HEAD
git push && git push origin fase-1
```

## Paso 1: Activar Kubernetes en Docker Desktop

1. Docker Desktop → ⚙️ **Settings → Kubernetes** → activa **Enable Kubernetes**.
   - Si pregunta el tipo de clúster, elige **kubeadm** (1 nodo).
2. **Apply & restart** y espera a que diga **Kubernetes running** (abajo a la izquierda).
3. Verifica en Git Bash:

```bash
kubectl config use-context docker-desktop
kubectl get nodes
```

Debe aparecer el nodo `docker-desktop` en estado `Ready`.

## Paso 2: Asignar memoria suficiente (equipo de 16 GB)

Crea el archivo `C:\Users\PedroJavierMartinezD\.wslconfig` con este contenido:

```ini
[wsl2]
memory=10GB
swap=4GB
```

Luego, en PowerShell: `wsl --shutdown` y vuelve a abrir Docker Desktop.

## Paso 3: Instalar Helm

En PowerShell:

```powershell
winget install -e --id Helm.Helm
```

Cierra y abre Git Bash, y verifica con `helm version`.

## Paso 4: Instalar Prometheus + Grafana

```bash
bash scripts/instalar-monitoreo.sh
```

Tarda de 3 a 6 minutos. Al final muestra la URL de Grafana (http://localhost:30030), el usuario `admin` y la contraseña.

## Paso 5: Levantar Jenkins + SonarQube

```bash
docker compose -f jenkins/docker-compose.yml up -d --build
```

- Jenkins conserva tu configuración: el job, las credenciales y el usuario `pepo1999`.
- SonarQube tarda unos 2 minutos en arrancar: **http://localhost:9000**.

## Paso 6: Configurar SonarQube

1. Entra a http://localhost:9000 con `admin` / `admin` y define una contraseña nueva.
2. Avatar → **My Account → Security → Generate Tokens**:
   - Name: `jenkins`
   - Type: **Global Analysis Token**
   - Expires: 30 days
3. Copia el token (no lo pegues en el chat).
4. En Jenkins: **Manage Jenkins → Credentials → Global → Add Credentials**:

| Campo | Valor |
|---|---|
| Kind | **Secret text** |
| Secret | el token de SonarQube |
| ID | `sonarqube-token` |

## Paso 7: Dar acceso a Kubernetes a Jenkins

El kubeconfig de Docker Desktop apunta a `https://127.0.0.1:6443`, que dentro del contenedor de Jenkins es el propio contenedor. Por eso se genera un kubeconfig exclusivo para Jenkins que apunta a `kubernetes.docker.internal`, nombre que `jenkins/docker-compose.yml` resuelve hacia el host:

```bash
kubectl config view --minify --flatten --context docker-desktop > ~/.kube/config-jenkins
sed -i 's#https://127.0.0.1:6443#https://kubernetes.docker.internal:6443#' ~/.kube/config-jenkins

# Prueba dentro de Jenkins
docker cp ~/.kube/config-jenkins jenkins-lab3:/tmp/kc
MSYS_NO_PATHCONV=1 docker exec jenkins-lab3 kubectl --kubeconfig /tmp/kc get nodes
MSYS_NO_PATHCONV=1 docker exec jenkins-lab3 rm /tmp/kc
```

> El archivo contiene credenciales de administrador del clúster: no se sube al repositorio.

En Jenkins: **Add Credentials**:

| Campo | Valor |
|---|---|
| Kind | **Secret file** |
| File | `C:\Users\PedroJavierMartinezD\.kube\config-jenkins` |
| ID | `kubeconfig` |

## Paso 8: Configurar Snyk

1. Regístrate en https://app.snyk.io con tu cuenta de GitHub **Pepo1999** (plan Free).
2. Avatar → **Account settings → General → Auth Token** → copia el token.
3. En GitHub: repo → **Settings → Secrets and variables → Actions → New repository secret**:
   - Name: `SNYK_TOKEN`
   - Secret: el token de Snyk

## Paso 9: Subir los cambios (dispara el CI)

```bash
mv ci.yml .github/workflows/ci.yml
git add .
git status
git commit -m "feat(fase-2): SonarQube, Snyk, métricas Prometheus, Grafana y despliegue en Kubernetes"
git push
```

📸 **CI en GitHub Actions:**

- `10-gha-pipeline.png`: grafo con los jobs `lint`, `test`, `docker-build`, `snyk`, `k8s-validate` y `codeql` en verde.
- `11-gha-snyk.png`: job **Snyk**, paso *dependencias Python*.

## Paso 10: Ejecutar el CD en Jenkins

Job → **Build with Parameters** → `DEPLOY_ENV=dev`, `DEPLOY_TARGET=kubernetes` → **Build**.

📸 **CD en Jenkins y SonarQube:**

- `12-jenkins-stages.png`: Stage View con todos los stages en verde, incluido **SonarQube Analysis**.
- `13-jenkins-sonar-log.png`: log del stage SonarQube con `QUALITY GATE STATUS: PASSED`.
- `14-sonarqube-overview.png`: http://localhost:9000 → proyecto `lab3-cicd-devops` (Overview).
- `15-sonarqube-issues.png`: pestaña **Issues** o **Security Hotspots**.

Verifica el despliegue:

```bash
kubectl get pods,svc -n lab3-dev
curl http://localhost:30080/api/v1/info
```

## Paso 11: Generar tráfico y revisar Grafana

```bash
bash scripts/generar-trafico.sh http://localhost:30080 300
```

Mientras corre, abre Grafana (http://localhost:30030) → **Dashboards → Lab3 CI/CD DevOps - Aplicación**.

📸 **Monitoreo:**

- `16-grafana-dashboard.png`: dashboard completo (pods, CPU, memoria, req/s, latencia).
- `17-grafana-k8s-pods.png`: dashboard **Kubernetes / Compute Resources / Namespace (Pods)** con namespace `lab3-dev`.
- `18-prometheus-targets.png`: http://localhost:30090/targets con `serviceMonitor/lab3-dev/lab3-cicd-devops` en **UP**.

## Paso 12: Probar una alerta

```bash
kubectl scale deployment lab3-cicd-devops -n lab3-dev --replicas=0
```

Espera unos 2 o 3 minutos.

📸 `19-grafana-alerta.png`: Grafana → **Alerting → Alert rules**, con `Lab3TargetMissing` en **Firing**.

Restaura la app:

```bash
kubectl scale deployment lab3-cicd-devops -n lab3-dev --replicas=2
```

## Paso 13: Snyk en la web

📸 `20-snyk-proyectos.png`: https://app.snyk.io → **Projects**, con `lab3-cicd-devops-deps` y `lab3-cicd-devops-image` y sus vulnerabilidades.

---

## Solución de problemas

| Síntoma | Solución |
|---|---|
| SonarQube se reinicia o no arranca | `docker logs sonarqube-lab3`; confirma la memoria del paso 2 |
| Stage SonarQube: `Not authorized` | Revisa la credencial `sonarqube-token` |
| Stage Deploy: `connection refused 127.0.0.1:6443` | La credencial `kubeconfig` debe usar `config-jenkins` (paso 7), no `config` |
| Pods en `ImagePullBackOff` | Confirma que el stage Push publicó la imagen en DockerHub |
| Dashboard sin datos de tráfico | Ejecuta el paso 11 y espera 1 o 2 minutos |
| Equipo lento | Detén SonarQube cuando no lo uses: `docker stop sonarqube-lab3` |
