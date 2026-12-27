from pathlib import Path

import pytest

from traffic_service.config import (
    DEFAULT_DB_PATH,
    DEFAULT_RATE_LIMIT,
    get_db_path,
    get_rate_limit,
)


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


@pytest.mark.parametrize(
    ("value", "expected"), [(None, DEFAULT_RATE_LIMIT), ("", DEFAULT_RATE_LIMIT), ("7", 7), ("0", 0)]
)
def test_rate_limit(monkeypatch, value, expected) -> None:
    if value is None:
        monkeypatch.delenv("TRAFFIC_RATE_LIMIT", raising=False)
    else:
        monkeypatch.setenv("TRAFFIC_RATE_LIMIT", value)
    assert get_rate_limit() == expected


@pytest.mark.parametrize("value", ["fast", "-1", "1.5"])
def test_invalid_rate_limit_stops_the_start(monkeypatch, value) -> None:
    monkeypatch.setenv("TRAFFIC_RATE_LIMIT", value)
    with pytest.raises(ValueError, match="TRAFFIC_RATE_LIMIT"):
        get_rate_limit()
