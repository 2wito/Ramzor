"""Checks that the installed package skeleton can be imported."""

from importlib import import_module

import pytest

MODULE = "traffic_service.modules.traffic_lights"


@pytest.mark.parametrize(
    "package",
    [
        "traffic_service.shared",
        f"{MODULE}.domain",
        f"{MODULE}.application",
        f"{MODULE}.adapters.api",
        f"{MODULE}.adapters.sqlite",
    ],
)
def test_package_is_importable(package: str) -> None:
    assert import_module(package).__name__ == package
