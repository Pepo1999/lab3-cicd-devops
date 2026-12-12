# syntax=docker/dockerfile:1
# ---------------------------------------------------------------------------
# Dockerfile multi-stage para lab3-cicd-devops
#   builder -> instala dependencias de producción en un virtualenv aislado
#   test    -> (opcional, --target test) ejecuta lint + pruebas dentro de la imagen
#   runtime -> imagen final liviana, sin herramientas de build, usuario no root
# ---------------------------------------------------------------------------
ARG PYTHON_VERSION=3.12

# ---------- Etapa 1: builder ----------
FROM python:${PYTHON_VERSION}-slim AS builder
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt

# ---------- Etapa 2: test (usada por Jenkins: docker build --target test) ----------
FROM builder AS test
ENV PATH="/opt/venv/bin:${PATH}"
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt
COPY pyproject.toml .
COPY src/ src/
COPY tests/ tests/
# coverage.xml queda en la imagen para que Jenkins lo extraiga y lo envíe a SonarQube
RUN ruff check . && pytest --cov --cov-report=term-missing --cov-report=xml:/build/coverage.xml

# ---------- Etapa 3: runtime (imagen publicada) ----------
FROM python:${PYTHON_VERSION}-slim AS runtime
ARG APP_VERSION=dev
LABEL org.opencontainers.image.title="lab3-cicd-devops" \
      org.opencontainers.image.source="https://github.com/Pepo1999/lab3-cicd-devops" \
      org.opencontainers.image.version="${APP_VERSION}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}" \
    APP_VERSION=${APP_VERSION} \
    PORT=5000

# Remediación de hallazgos de Trivy/Snyk (fase 2): parches de seguridad del SO base
# (openssl, zstd...) y setuptools >= 78.1.1 (CVE-2025-47273) en el Python del sistema
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir --upgrade pip "setuptools>=78.1.1"

# Usuario sin privilegios con UID numérico (requerido por runAsNonRoot en Kubernetes)
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home app

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app src/ ./

USER 10001
EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=2)" || exit 1

# 1 proceso con 4 hilos: las métricas Prometheus viven en memoria del proceso,
# así /metrics refleja todo el tráfico del pod (la escala se hace con réplicas)
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--access-logfile", "-", "wsgi:app"]
