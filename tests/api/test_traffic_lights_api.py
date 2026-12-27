"""The four operations, from HTTP down to a real SQLite file."""

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from traffic_service.main import create_app

URL = "/traffic-lights"


def create_light(client) -> dict:
    return client.post(URL).json()


def change_state(client, light_id, state):
    return client.patch(f"{URL}/{light_id}/state", json={"state": state})


def test_create_returns_a_red_light(client) -> None:
    response = client.post(URL)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "state"}
    assert UUID(body["id"])
    assert body["state"] == "red"


def test_get_one(client) -> None:
    create_light(client)
    light = create_light(client)

    response = client.get(f"{URL}/{light['id']}")

    assert response.status_code == 200
    assert response.json() == light


def test_list(client) -> None:
    assert client.get(URL).json() == []
    lights = [create_light(client) for _ in range(3)]

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == lights


def test_change_state_through_the_full_cycle(client) -> None:
    light_id = create_light(client)["id"]

    for state in ("green", "yellow", "red"):
        response = change_state(client, light_id, state)
        assert response.status_code == 200
        assert response.json() == {"id": light_id, "state": state}
        assert client.get(f"{URL}/{light_id}").json()["state"] == state


@pytest.mark.parametrize(
    "body",
    [
        {"state": "blue"},
        {"state": "GREEN"},
        {"state": ""},
        {"state": None},
        {"state": 1},
        {},
        [],
        {"state": "green", "id": "other"},
    ],
)
def test_invalid_body_is_rejected_and_nothing_changes(client, body) -> None:
    light = create_light(client)

    response = client.patch(f"{URL}/{light['id']}/state", json=body)

    assert response.status_code == 422
    assert client.get(f"{URL}/{light['id']}").json() == light


@pytest.mark.parametrize("content", ["", "{not json"])
def test_malformed_json_is_rejected(client, content) -> None:
    light = create_light(client)

    response = client.patch(
        f"{URL}/{light['id']}/state",
        content=content,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422


def test_malformed_id_is_rejected(client) -> None:
    assert client.get(f"{URL}/not-a-uuid").status_code == 422
    assert change_state(client, "123", "green").status_code == 422


def test_data_survives_a_restart(client, db_path) -> None:
    light = create_light(client)

    with TestClient(create_app(db_path)) as restarted:
        assert restarted.get(URL).json() == [light]


def test_shutdown_closes_the_database(db_path) -> None:
    with TestClient(create_app(db_path)) as client:
        create_light(client)

    assert [file.name for file in db_path.parent.iterdir()] == [db_path.name]


def test_apps_are_isolated(client, tmp_path) -> None:
    create_light(client)

    with TestClient(create_app(tmp_path / f"{uuid4()}.db")) as other:
        assert other.get(URL).json() == []
