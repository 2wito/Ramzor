"""SQLite implementation of the TrafficLightRepository port."""

from pathlib import Path
from uuid import UUID

from .....shared.errors import StorageError
from .....shared.sqlite import open_connection
from .....shared.write_queue import SqliteWriteQueue
from ...application.ports import TrafficLightPage
from ...domain.errors import InvalidName
from ...domain.models import LightState, TrafficLight


class SqliteTrafficLightRepository:
    def __init__(self, path: Path, writes: SqliteWriteQueue) -> None:
        self._path = path
        self._writes = writes

    def add(self, light: TrafficLight) -> None:
        self._writes.run(
            lambda connection: connection.execute(
                "INSERT INTO traffic_lights (id, name, state) VALUES (?, ?, ?)",
                (str(light.id), light.name, light.state.value),
            )
        )

    def get(self, light_id: UUID) -> TrafficLight | None:
        with open_connection(self._path) as connection:
            row = connection.execute(
                "SELECT id, name, state FROM traffic_lights WHERE id = ?",
                (str(light_id),),
            ).fetchone()
        return None if row is None else _to_light(row)

    def list_page(self, limit: int, offset: int) -> TrafficLightPage:
        with open_connection(self._path) as connection:
            # One transaction, so the total always matches the listed lights.
            connection.execute("BEGIN")
            rows = connection.execute(
                "SELECT id, name, state FROM traffic_lights "
                "ORDER BY position LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
            (total,) = connection.execute(
                "SELECT COUNT(*) FROM traffic_lights"
            ).fetchone()
        return TrafficLightPage([_to_light(row) for row in rows], total)

    def update(self, light: TrafficLight, expected_state: LightState) -> bool:
        return self._change_one(
            "UPDATE traffic_lights SET state = ? WHERE id = ? AND state = ?",
            (light.state.value, str(light.id), expected_state.value),
        )

    def rename(self, light_id: UUID, name: str) -> bool:
        return self._change_one(
            "UPDATE traffic_lights SET name = ? WHERE id = ?", (name, str(light_id))
        )

    def delete(self, light_id: UUID) -> bool:
        return self._change_one(
            "DELETE FROM traffic_lights WHERE id = ?", (str(light_id),)
        )

    def _change_one(self, sql: str, values: tuple[str, ...]) -> bool:
        """Run the write and return whether it found its light."""
        changed_rows = self._writes.run(
            lambda connection: connection.execute(sql, values).rowcount
        )
        return changed_rows == 1


def _to_light(row: tuple[str, str, str]) -> TrafficLight:
    light_id, name, state = row
    try:
        return TrafficLight(id=UUID(light_id), name=name, state=LightState(state))
    except (ValueError, InvalidName) as error:
        raise StorageError(f"Corrupt traffic light row: {row!r}") from error
