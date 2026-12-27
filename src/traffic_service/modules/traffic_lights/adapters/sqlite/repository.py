"""SQLite implementation of the TrafficLightRepository port."""

from pathlib import Path
from uuid import UUID

from .....shared.errors import StorageError
from .....shared.sqlite import open_connection
from ...domain.models import LightState, TrafficLight


class SqliteTrafficLightRepository:
    def __init__(self, path: Path) -> None:
        self._path = path

    def add(self, light: TrafficLight) -> None:
        with open_connection(self._path) as connection:
            connection.execute(
                "INSERT INTO traffic_lights (id, state) VALUES (?, ?)",
                (str(light.id), light.state.value),
            )

    def get(self, light_id: UUID) -> TrafficLight | None:
        with open_connection(self._path) as connection:
            row = connection.execute(
                "SELECT id, state FROM traffic_lights WHERE id = ?", (str(light_id),)
            ).fetchone()
        return None if row is None else _to_light(row)

    def list_all(self) -> list[TrafficLight]:
        with open_connection(self._path) as connection:
            rows = connection.execute(
                "SELECT id, state FROM traffic_lights ORDER BY position"
            ).fetchall()
        return [_to_light(row) for row in rows]

    def update(self, light: TrafficLight, expected_state: LightState) -> bool:
        with open_connection(self._path) as connection:
            cursor = connection.execute(
                "UPDATE traffic_lights SET state = ? WHERE id = ? AND state = ?",
                (light.state.value, str(light.id), expected_state.value),
            )
        return cursor.rowcount == 1


def _to_light(row: tuple[str, str]) -> TrafficLight:
    light_id, state = row
    try:
        return TrafficLight(id=UUID(light_id), state=LightState(state))
    except ValueError as error:
        raise StorageError(f"Corrupt traffic light row: {row!r}") from error
