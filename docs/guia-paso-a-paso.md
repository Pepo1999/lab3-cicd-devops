# Guía paso a paso: configuración, ejecución y evidencias

Esta guía es para el estudiante. Sigue el orden indicado y toma las capturas marcadas con 📸.

**Prerrequisitos:** Git, Docker Desktop (o Docker Engine) en ejecución, y cuentas en GitHub (`Pepo1999`) y DockerHub.

---

## Paso 1: Ajustar tu usuario de DockerHub

En el `Jenkinsfile`, línea `DOCKERHUB_USER = 'pepo1999'`, pon tu usuario real de DockerHub, siempre en minúsculas. Haz lo mismo en el valor por defecto de `docker-compose.yml`.

## Paso 2: Entorno local (ya hecho)

Git, Python 3.11, Docker Desktop (con WSL 2) y el repositorio clonado en `~/Documents/lab3-cicd-devops`.

## Paso 3: Validar que todo pasa antes de subir

Con el entorno virtual activo (`source .venv/Scripts/activate` en Git Bash):

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && pytest --cov
docker build -t lab3-cicd-devops:local .
docker run --rm -d -p 5000:5000 --name lab3 lab3-cicd-devops:local
curl http://127.0.0.1:5000/health
docker rm -f lab3
```

## Paso 4: Subir el código

```bash
git add .
git status            # verifica que NO aparezca .venv/
git commit -m "feat: pipelines CI (GitHub Actions) y CD (Jenkins), Docker, k8s y documentación"
git push
```

> Si aparece `Permission ... denied to PedroDataKnow`, el equipo está usando la cuenta de trabajo:
> `git remote set-url origin https://Pepo1999@github.com/Pepo1999/lab3-cicd-devops.git` y autentica con **Pepo1999** (ventana de incógnito).

El push dispara la CI automáticamente. Abre la pestaña **Actions** del repositorio.

## Paso 5: Evidenciar la ejecución automática con push y PR

```bash
git checkout -b develop
git push -u origin develop          # dispara CI por push en develop

git checkout -b feature/readme-badge
echo "" >> README.md
git commit -am "docs: ajuste menor"
git push -u origin feature/readme-badge
```

Ahora abre un **Pull Request** de `feature/readme-badge` hacia `develop` en GitHub. Verás los checks corriendo en el PR.

📸 **Capturas de GitHub Actions** (guárdalas en `docs/img/`):

| Archivo | Qué capturar |
|---|---|
| `01-gha-runs.png` | Pestaña *Actions* con varias ejecuciones (eventos *push* y *pull_request*) en verde |
| `02-gha-jobs.png` | Una ejecución abierta mostrando el grafo `lint → test (x3) → docker-build` y `codeql` |
| `03-gha-tests.png` | Job *Tests* expandido en el paso de pytest con la tabla de cobertura, más la sección *Artifacts* al final del resumen |
| *(extra)* | El PR con los checks en verde |

## Paso 6: Preparar DockerHub

1. Entra a https://hub.docker.com, ve a *Account settings → Personal access tokens* y pulsa *Generate new token*.
2. Usa como descripción `jenkins-lab3` y como permisos **Read & Write**.
3. Copia el token. Solo se muestra una vez.

## Paso 7: Levantar Jenkins local en Docker

Desde la raíz del repositorio:

```bash
docker compose -f jenkins/docker-compose.yml up -d --build
```

La primera vez tarda unos minutos porque instala Docker CLI, kubectl y los plugins. Luego:

```bash
docker exec jenkins-lab3 cat /var/jenkins_home/secrets/initialAdminPassword
```

1. Abre http://localhost:8080 y pega la contraseña.
2. Elige **Install suggested plugins**.
3. Crea tu usuario administrador.

Verifica que Jenkins ve Docker:

```bash
docker exec jenkins-lab3 docker version
```

## Paso 8: Crear la credencial de DockerHub en Jenkins

En *Manage Jenkins → Credentials → System → Global credentials → Add Credentials*:

| Campo | Valor |
|---|---|
| Kind | Username with password |
| Username | tu usuario de DockerHub |
| Password | el access token del paso 6 |
| ID | `dockerhub-credentials` (debe ser exactamente este) |

> La credencial `kubeconfig` (Secret file) solo hace falta si eliges `DEPLOY_TARGET=kubernetes`. Para esta entrega usa `docker-compose`.

## Paso 9: Crear el Pipeline job

1. En *New Item*, escribe el nombre `lab3-cicd-devops-cd`, elige **Pipeline** y pulsa OK.
2. En *Pipeline → Definition* elige **Pipeline script from SCM**:
   - SCM: Git
   - Repository URL: `https://github.com/Pepo1999/lab3-cicd-devops.git`
   - Branch: `*/main`
   - Script Path: `Jenkinsfile`
3. Guarda.

📸 `04-jenkins-config.png`: la sección *Pipeline* configurada.

## Paso 10: Ejecutar el pipeline

1. La **primera** ejecución pulsa *Build Now*. Jenkins todavía no conoce los parámetros, así que corre con los valores por defecto (`dev`, `docker-compose`).
2. Desde la segunda ya aparece **Build with Parameters**. Lanza una con `DEPLOY_ENV=dev` y `DEPLOY_TARGET=docker-compose`.
3. Al terminar, verifica la app:
   ```bash
   curl http://localhost:8081/api/v1/info
   ```

> Opcional: lanza con `DEPLOY_ENV=prod` para evidenciar el stage **Approval**, que pide aprobación manual.

📸 **Capturas de Jenkins y DockerHub:**

| Archivo | Qué capturar |
|---|---|
| `05-jenkins-stages.png` | *Stage View* (o *Pipeline Graph*) con los 8 stages en verde |
| `06-jenkins-console.png` | *Console Output* donde se vea la tabla de Trivy y el `docker push` |
| `07-dockerhub-tags.png` | Repositorio `lab3-cicd-devops` en DockerHub con los tags `N-sha` y `dev-latest` |
| `08-app-running.png` | Navegador o terminal mostrando `http://localhost:8081/api/v1/info` con la versión desplegada |

## Paso 11: Subir las evidencias

```bash
git checkout main
git add docs/img/*.png
git commit -m "docs: evidencias de ejecución CI/CD"
git push
```

Comprueba que las imágenes se ven en `docs/documentacion-tecnica.md` en GitHub.

## Paso 12: Exportar la documentación a PDF (si piden PDF)

Opciones:

- Abrir `docs/documentacion-tecnica.md` en VS Code con la extensión *Markdown PDF* y usar *Export (pdf)*.
- O con Pandoc: `pandoc docs/documentacion-tecnica.md -o documentacion-tecnica.pdf`

---

## Solución de problemas

| Síntoma | Solución |
|---|---|
| `permission denied ... docker.sock` en Jenkins | Verifica `user: root` en `jenkins/docker-compose.yml` y recrea el contenedor con `up -d --force-recreate` |
| `denied: requested access to the resource is denied` al hacer push | El `DOCKERHUB_USER` del Jenkinsfile no coincide con el usuario de la credencial, o el token no tiene permiso *Write* |
| No aparece *Build with Parameters* | Es normal en el primer build; ejecútalo una vez |
| Error `cleanWs` no encontrado | Instala el plugin *Workspace Cleanup* (ya viene en la imagen de `jenkins/`) |
| Puerto 8081 ocupado | Cambia el puerto en el mapa `HOST_PORT` del stage Checkout |
| CodeQL falla en un repo privado | CodeQL es gratis solo en repos públicos; deja el repo público o elimina ese job |
