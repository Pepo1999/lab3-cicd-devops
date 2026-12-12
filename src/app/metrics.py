"""Instrumentación Prometheus de la aplicación (fase 2: monitoreo)."""

from flask import Flask
from prometheus_client import CollectorRegistry, Counter
from prometheus_flask_exporter import PrometheusMetrics

# Endpoints técnicos que no se cuentan como tráfico de negocio
EXCLUDED_PATHS = ["/metrics", "/health", "/ready"]


def init_metrics(app: Flask) -> PrometheusMetrics:
    """Expone /metrics con métricas HTTP, info de versión y métricas de negocio.

    Se usa un registro propio por aplicación para que cada app creada en las
    pruebas tenga sus métricas aisladas.
    """
    registry = CollectorRegistry(auto_describe=True)
    metrics = PrometheusMetrics(
        app,
        registry=registry,
        group_by="endpoint",
        excluded_paths=EXCLUDED_PATHS,
    )
    metrics.info(
        "app_info",
        "Versión y entorno de la aplicación desplegada",
        version=app.config["APP_VERSION"],
        environment=app.config["APP_ENV"],
    )
    app.extensions["tasks_created_counter"] = Counter(
        "app_tasks_created",
        "Total de tareas creadas mediante la API",
        registry=registry,
    )
    return metrics
