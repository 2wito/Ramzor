from pathlib import Path

import pytest

from traffic_service.config import DEFAULT_DB_PATH, get_db_path


def test_path_comes_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("TRAFFIC_DB_PATH", "custom.db")
    assert get_db_path() == Path("custom.db")


@pytest.mark.parametrize("value", [None, "", "  "])
def test_default_path(monkeypatch, value) -> None:
    if value is None:
        monkeypatch.delenv("TRAFFIC_DB_PATH", raising=False)
    else:
        monkeypatch.setenv("TRAFFIC_DB_PATH", value)
    assert get_db_path() == DEFAULT_DB_PATH
