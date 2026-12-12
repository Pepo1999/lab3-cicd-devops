"""Unit tests for lab3-cicd-devops."""

import pytest

from app import create_app


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "APP_VERSION": "1.0.0-test", "APP_ENV": "test"})
    with app.test_client() as test_client:
        yield test_client


def test_index_returns_welcome_message(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Bienvenido" in response.get_json()["message"]


def test_health_endpoint_is_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_ready_endpoint_is_ready(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ready"


def test_info_exposes_version_and_environment(client):
    data = client.get("/api/v1/info").get_json()
    assert data["name"] == "lab3-cicd-devops"
    assert data["version"] == "1.0.0-test"
    assert data["environment"] == "test"


def test_create_and_list_tasks(client):
    created = client.post("/api/v1/tasks", json={"title": "Configurar CI"})
    assert created.status_code == 201
    assert created.get_json() == {"id": 1, "title": "Configurar CI", "done": False}

    listed = client.get("/api/v1/tasks").get_json()
    assert listed["count"] == 1
    assert listed["tasks"][0]["title"] == "Configurar CI"


@pytest.mark.parametrize("payload", [{}, {"title": ""}, {"title": "   "}, {"title": "x" * 101}])
def test_create_task_validates_title(client, payload):
    response = client.post("/api/v1/tasks", json=payload)
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_unknown_route_returns_json_404(client):
    response = client.get("/no-existe")
    assert response.status_code == 404
    assert response.get_json() == {"error": "not found"}


def test_metrics_endpoint_exposes_prometheus_metrics(client):
    client.get("/api/v1/info")
    client.post("/api/v1/tasks", json={"title": "Monitorear la app"})

    response = client.get("/metrics")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "flask_http_request_total" in body
    assert "flask_http_request_duration_seconds_bucket" in body
    assert "app_tasks_created_total 1.0" in body
    assert 'version="1.0.0-test"' in body
