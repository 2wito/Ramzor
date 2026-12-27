"""The four operations, from HTTP down to a real SQLite file."""

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from traffic_service.main import create_app

URL = "/traffic-lights"


def create_light(client) -> dict:
    return client.post(URL, json={"name": "Main"}).json()


def change_state(client, light_id, state):
    return client.patch(f"{URL}/{light_id}/state", json={"state": state})


def test_create_returns_a_red_light(client) -> None:
    response = client.post(URL, json={"name": "Main"})

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "name", "state"}
    assert UUID(body["id"])
    assert body["state"] == "red"


def test_get_one(client) -> None:
    create_light(client)
    light = create_light(client)

    response = client.get(f"{URL}/{light['id']}")

    assert response.status_code == 200
    assert response.json() == light


def test_list(client) -> None:
    assert client.get(URL).json()["items"] == []
    lights = [create_light(client) for _ in range(3)]

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {"items": lights, "total": 3}


def test_list_in_pages(client) -> None:
    lights = [create_light(client) for _ in range(5)]

    def page(**params):
        return client.get(URL, params=params).json()

    assert page(limit=2) == {"items": lights[:2], "total": 5}
    assert page(limit=2, offset=4) == {"items": lights[4:], "total": 5}
    assert page(offset=5) == {"items": [], "total": 5}
    assert page(limit=100, offset=10**9) == {"items": [], "total": 5}


def test_default_page_holds_50_lights(client) -> None:
    for _ in range(51):
        create_light(client)

    body = client.get(URL).json()

    assert (len(body["items"]), body["total"]) == (50, 51)


@pytest.mark.parametrize(
    "query",
    ["limit=0", "limit=-1", "limit=101", "limit=x", "limit=", "offset=-1", f"offset={10**30}"],
)
def test_invalid_page_is_rejected(client, query) -> None:
    response = client.get(f"{URL}?{query}")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_change_state_through_the_full_cycle(client) -> None:
    light_id = create_light(client)["id"]

    for state in ("green", "yellow", "red"):
        response = change_state(client, light_id, state)
        assert response.status_code == 200
        assert response.json() == {"id": light_id, "name": "Main", "state": state}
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
        assert restarted.get(URL).json()["items"] == [light]


def test_shutdown_closes_the_database(db_path) -> None:
    with TestClient(create_app(db_path)) as client:
        create_light(client)

    assert [file.name for file in db_path.parent.iterdir()] == [db_path.name]


def test_apps_are_isolated(client, tmp_path) -> None:
    create_light(client)

    with TestClient(create_app(tmp_path / f"{uuid4()}.db")) as other:
        assert other.get(URL).json()["items"] == []


def test_create_with_a_name(client) -> None:
    response = client.post(URL, json={"name": "  רחוב הרצל 5 "})

    assert response.status_code == 201
    assert response.json()["name"] == "רחוב הרצל 5"


def test_rename(client) -> None:
    light = create_light(client)

    response = client.patch(f"{URL}/{light['id']}/name", json={"name": "New"})

    assert response.status_code == 200
    assert response.json() == light | {"name": "New"}
    assert client.get(f"{URL}/{light['id']}").json()["name"] == "New"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"name": "  "}, "invalid_name"),
        ({"name": "x" * 51}, "invalid_name"),
        ({"name": "a\nb"}, "invalid_name"),
        ({"name": None}, "validation_error"),
        ({"name": 5}, "validation_error"),
        ({}, "validation_error"),
        ({"name": "New", "state": "green"}, "validation_error"),
    ],
)
def test_invalid_name_changes_nothing(client, body, code) -> None:
    light = create_light(client)

    for response in (
        client.post(URL, json=body),
        client.patch(f"{URL}/{light['id']}/name", json=body),
    ):
        assert response.status_code == 422
        assert response.json()["error"]["code"] == code
    assert client.get(URL).json() == {"items": [light], "total": 1}


def test_create_without_a_body_is_rejected(client) -> None:
    assert client.post(URL).status_code == 422


def test_delete(client) -> None:
    light, other = create_light(client), create_light(client)
    url = f"{URL}/{light['id']}"

    response = client.delete(url)

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(URL).json() == {"items": [other], "total": 1}
    for repeated in (
        client.delete(url),
        client.get(url),
        client.patch(f"{url}/name", json={"name": "New"}),
        change_state(client, light["id"], "green"),
    ):
        assert repeated.status_code == 404
        assert repeated.json()["error"]["code"] == "traffic_light_not_found"


def test_delete_from_another_site_is_refused(client) -> None:
    url = f"{URL}/{create_light(client)['id']}"

    assert client.delete(url, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get(url).status_code == 200
