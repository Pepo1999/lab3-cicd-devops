"""HTTP routes for lab3-cicd-devops Flask application."""

# importa Blueprint para crear un conjunto de rutas agrupadas
# importa current_app para acceder a la aplicación actual
# importa jsonify para devolver respuestas JSON
# importa request para acceder a los datos de la solicitud HTTP

from flask import Blueprint, current_app, jsonify, request

# Define un blueprint llamado "main" para agrupar las rutas de la aplicación
bp = Blueprint("main", __name__)


def _tasks() -> list:
    """Devuelve la lista de tareas almacenadas en la aplicación Flask."""
    return current_app.extensions["tasks"]


@bp.get("/")
def index():
    """Página de inicio de la aplicación Flask de lab3-cicd-devops."""
    return jsonify(
        message="Bienvenido a la aplicación Flask de lab3-cicd-devops",
        docs=["/health", "/ready", "/api/v1/info", "/api/v1/tasks"],
    )


@bp.get("/health")
def health():
    """Devuelve el estado de salud de la aplicación Flask."""
    return jsonify(status="ok"), 200


@bp.get("/ready")
def ready():
    """Devuelve el estado de listo de la aplicación Flask."""
    return jsonify(status="ready"), 200


@bp.get("/api/v1/info")
def info():
    """Devuelve información sobre la aplicación Flask, incluyendo nombre, versión y entorno."""
    cfg = current_app.config
    return jsonify(
        name=cfg["APP_NAME"],
        version=cfg["APP_VERSION"],
        environment=cfg["APP_ENV"],
    )


@bp.get("/api/v1/tasks")
def list_tasks():
    return jsonify(tasks=_tasks(), count=len(_tasks()))


@bp.post("/api/v1/tasks")
def create_task():
    payload = request.get_json(silent=True) or {}
    title = str(payload.get("title", "")).strip()
    if not title:
        return jsonify(error="El título de la tarea es obligatorio"), 400
    if len(title) > 100:
        return jsonify(error="El título de la tarea no puede exceder 100 caracteres"), 400

    task = {"id": len(_tasks()) + 1, "title": title, "done": False}
    _tasks().append(task)
    current_app.extensions["tasks_created_counter"].inc()
    return jsonify(task), 201
