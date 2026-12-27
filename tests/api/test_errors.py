"""Every failure returns the right status, one shape, and no internal details."""

import sqlite3
from contextlib import closing
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from traffic_service.main import create_app
from traffic_service.modules.traffic_lights.adapters.sqlite.repository import (
    SqliteTrafficLightRepository,
)

URL = "/traffic-lights"


def assert_error(response, status: int, code: str) -> str:
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    return body["error"]["message"]


def create_light(client) -> dict:
    return client.post(URL, json={"name": "Main"}).json()


def change_state(client, light_id, state):
    return client.patch(f"{URL}/{light_id}/state", json={"state": state})


def test_unknown_light(client) -> None:
    light_id = str(uuid4())

    for response in (
        client.get(f"{URL}/{light_id}"),
        change_state(client, light_id, "green"),
    ):
        assert light_id in assert_error(response, 404, "traffic_light_not_found")
    assert client.get(URL).json()["items"] == []


@pytest.mark.parametrize("state", ["yellow", "red"])
def test_forbidden_transition_changes_nothing(client, state) -> None:
    light = create_light(client)

    assert_error(change_state(client, light["id"], state), 409, "invalid_state_transition")

    assert client.get(f"{URL}/{light['id']}").json() == light


def test_concurrent_change(client, monkeypatch) -> None:
    light = create_light(client)
    monkeypatch.setattr(
        SqliteTrafficLightRepository, "update", lambda *args, **kwargs: False
    )

    response = change_state(client, light["id"], "green")

    assert_error(response, 409, "concurrent_state_change")


def test_invalid_color_message_names_the_field_and_options(client) -> None:
    response = change_state(client, create_light(client)["id"], "blue")

    message = assert_error(response, 422, "validation_error")
    for expected in ("state", "red", "yellow", "green"):
        assert expected in message


def test_malformed_id(client) -> None:
    message = assert_error(client.get(f"{URL}/abc"), 422, "validation_error")
    assert "light_id" in message


@pytest.mark.parametrize("content", [b"", b"{not json", b'{"state": "green", "\\ud800": 1}'])
def test_malformed_body(client, content) -> None:
    response = client.patch(
        f"{URL}/{create_light(client)['id']}/state",
        content=content,
        headers={"Content-Type": "application/json"},
    )

    assert_error(response, 422, "validation_error")


def test_error_message_stays_short(client) -> None:
    url = f"{URL}/{create_light(client)['id']}/state"
    many_fields = {f"field{number}": 1 for number in range(1000)}

    for body in (many_fields, {"x" * 10_000: 1}):
        message = assert_error(client.patch(url, json=body), 422, "validation_error")
        assert len(message) < 1000


def test_body_that_is_not_utf8(client) -> None:
    response = client.patch(
        f"{URL}/{create_light(client)['id']}/state",
        content=b"\xff\xfe{",
        headers={"Content-Type": "application/json"},
    )

    assert_error(response, 400, "bad_request")


def test_unknown_route(client) -> None:
    assert_error(client.get("/nope"), 404, "not_found")


def test_unsupported_method_keeps_the_allow_header(client) -> None:
    response = client.delete(URL)

    assert_error(response, 405, "method_not_allowed")
    assert "allow" in response.headers


def test_storage_failure_is_logged_but_not_exposed(client, db_path, caplog) -> None:
    with closing(sqlite3.connect(db_path)) as connection, connection:
        connection.execute("DROP TABLE traffic_lights")

    message = assert_error(client.get(URL), 500, "internal_error")

    assert "traffic_lights" not in message
    assert "SQLite" not in message
    assert "no such table" in caplog.text


def test_corrupt_data_is_logged_but_not_exposed(client, db_path, caplog) -> None:
    light = create_light(client)
    with closing(sqlite3.connect(db_path)) as connection, connection:
        connection.execute("PRAGMA ignore_check_constraints = 1")
        connection.execute("UPDATE traffic_lights SET state = 'purple'")

    message = assert_error(client.get(f"{URL}/{light['id']}"), 500, "internal_error")

    assert "purple" not in message
    assert "purple" in caplog.text


def test_unexpected_failure_is_not_exposed(db_path, monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(SqliteTrafficLightRepository, "list_page", fail)

    with TestClient(create_app(db_path), raise_server_exceptions=False) as client:
        message = assert_error(client.get(URL), 500, "internal_error")

    assert "secret" not in message


def test_error_shape_is_documented(client) -> None:
    schema = client.get("/openapi.json").json()
    responses = schema["paths"][f"{URL}/{{light_id}}/state"]["patch"]["responses"]

    for status in ("404", "409", "422"):
        content = responses[status]["content"]["application/json"]
        assert content["schema"]["$ref"].endswith("/ErrorResponse")
