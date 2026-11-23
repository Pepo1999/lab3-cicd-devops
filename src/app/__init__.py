"""Application factory for the Flask application."""

# import os para manejar variables de entorno
import os
# importar Flask y jsonify para crear la aplicación y manejar respuestas JSON
from flask import Flask, jsonify
# importar
from .routes import bp

def create_app(config: dict | None = None) -> Flask:
    """Crear y configurar la aplicación Flask."""
    app = Flask(__name__)
    app.config.update(
        APP_NAME="lab3-cicd-devops",
        APP_VERSION=os.getenv("APP_VERSION", "dev"),
        APP_ENV=os.getenv("APP_ENV", "local"),
    )
    if config:
        app.config.update(config)

    # Almacenamiento en memoria (en fases futuras sería una base de datos)
    # Inicializar la lista de tareas en las extensiones de la aplicación
    app.extensions["tasks"] = []

    # Registrar el blueprint de rutas
    app.register_blueprint(bp)

    # Manejar errores 404 con una respuesta JSON
    @app.errorhandler(404)

    # Definir una función para manejar errores 404 y devolver una respuesta JSON
    def not_found(_error):
        # Devolver una respuesta JSON con un mensaje de error y un código de estado 404
        return jsonify(error="Not found"), 404
    # Devolver la aplicación Flask configurada
    return app