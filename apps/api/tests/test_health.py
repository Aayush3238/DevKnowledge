"""Health endpoints and readiness aggregation."""

from __future__ import annotations

from fastapi.testclient import TestClient

from devknowledge.shared.health import CheckResult
from devknowledge.shared.routes import get_readiness_checks


def test_openapi_documents_health_endpoints(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    assert "/health/live" in spec["paths"]
    assert "/health/ready" in spec["paths"]


def test_live_reports_process_state(client: TestClient) -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "devknowledge-api"
    assert body["environment"] == "test"
    assert response.headers["X-Request-ID"]


def test_live_echoes_request_id(client: TestClient) -> None:
    response = client.get("/health/live", headers={"X-Request-ID": "caller-id-123"})
    assert response.headers["X-Request-ID"] == "caller-id-123"


def test_ready_when_all_checks_pass(client: TestClient, app) -> None:
    app.dependency_overrides[get_readiness_checks] = lambda: [
        CheckResult("database", True, "ok"),
        CheckResult("redis", True, "ok"),
        CheckResult("migrations", True, "0001_initial_schema"),
    ]
    response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["migrations"]["detail"] == "0001_initial_schema"


def test_ready_is_unavailable_when_a_check_fails(client: TestClient, app) -> None:
    app.dependency_overrides[get_readiness_checks] = lambda: [
        CheckResult("database", True, "ok"),
        CheckResult("redis", False, "unavailable: ConnectionError"),
        CheckResult("migrations", True, "0001_initial_schema"),
    ]
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"


async def test_readiness_services_report_failures_without_raising() -> None:
    from devknowledge.shared.health import check_redis

    class FailingRedis:
        async def ping(self) -> bool:
            raise ConnectionError("down")

    result = await check_redis(FailingRedis())
    assert result.ok is False
    assert "ConnectionError" in result.detail
