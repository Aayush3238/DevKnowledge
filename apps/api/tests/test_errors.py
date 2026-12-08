"""Error envelope consistency."""

from __future__ import annotations

from fastapi import Query
from fastapi.testclient import TestClient

from devknowledge.shared.errors import NotFoundError


def test_domain_error_uses_stable_envelope(client: TestClient, app) -> None:
    async def missing():
        raise NotFoundError("Repository not found")

    app.add_api_route("/_test/not_found", missing)

    response = client.get("/_test/not_found")
    assert response.status_code == 404
    body = response.json()["error"]
    assert body["code"] == "NOT_FOUND"
    assert body["message"] == "Repository not found"
    assert body["request_id"]


def test_validation_error_lists_field_errors(client: TestClient, app) -> None:
    async def needs_id(item_id: str = Query(...)):
        return {"item_id": item_id}

    app.add_api_route("/_test/needs_id", needs_id)

    response = client.get("/_test/needs_id")
    assert response.status_code == 400
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"]["field_errors"][0]["location"] == ["query", "item_id"]


def test_unhandled_error_never_leaks_details(client: TestClient, app) -> None:
    async def broken():
        raise RuntimeError("secret internal detail")

    app.add_api_route("/_test/broken", broken)

    response = client.get("/_test/broken")
    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "INTERNAL"
    assert "secret internal detail" not in response.text
