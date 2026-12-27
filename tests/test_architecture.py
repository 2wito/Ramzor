"""Keeps dependencies pointing inward, so adapters stay replaceable."""

import ast
import sys
from pathlib import Path

import pytest

import traffic_service

ROOT = Path(traffic_service.__file__).parent
LIGHTS = "traffic_service.modules.traffic_lights"
FORBIDDEN_STDLIB = {"sqlite3"}


def imported_modules(source: str, package: str) -> set[str]:
    """Return absolute names of everything the source imports."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            parents = package.split(".")
            base = parents[: len(parents) - node.level + 1] if node.level else []
            prefix = ".".join(base + ([node.module] if node.module else []))
            names.update(f"{prefix}.{alias.name}" for alias in node.names)
    return names


def imports_of(package: str) -> set[str]:
    folder = ROOT.parent.joinpath(*package.split("."))
    files = list(folder.rglob("*.py"))
    assert files, f"no files found in {package}"
    found = set()
    for file in files:
        file_package = ".".join(file.parent.relative_to(ROOT.parent).parts)
        found |= imported_modules(file.read_text(encoding="utf-8"), file_package)
    return found


def is_inside(name: str, packages: tuple[str, ...]) -> bool:
    return any(name == p or name.startswith(f"{p}.") for p in packages)


def is_plain_stdlib(name: str) -> bool:
    top = name.split(".")[0]
    return top in sys.stdlib_module_names and top not in FORBIDDEN_STDLIB


@pytest.mark.parametrize(
    ("package", "allowed"),
    [
        (f"{LIGHTS}.domain", (f"{LIGHTS}.domain",)),
        (f"{LIGHTS}.application", (f"{LIGHTS}.application", f"{LIGHTS}.domain")),
    ],
)
def test_core_uses_only_itself_and_the_standard_library(package, allowed) -> None:
    violations = {
        name
        for name in imports_of(package)
        if not is_plain_stdlib(name) and not is_inside(name, allowed)
    }
    assert violations == set()


@pytest.mark.parametrize(
    ("package", "forbidden"),
    [
        (f"{LIGHTS}.adapters.api", f"{LIGHTS}.adapters.sqlite"),
        (f"{LIGHTS}.adapters.sqlite", f"{LIGHTS}.adapters.api"),
        ("traffic_service.shared", "traffic_service.modules"),
    ],
)
def test_outer_packages_do_not_depend_on_each_other(package, forbidden) -> None:
    violations = {name for name in imports_of(package) if is_inside(name, (forbidden,))}
    assert violations == set()


def test_relative_and_absolute_imports_are_resolved() -> None:
    source = "import sqlite3\nfrom ..adapters.sqlite import schema\nfrom .ports import X"

    assert imported_modules(source, f"{LIGHTS}.application") == {
        "sqlite3",
        f"{LIGHTS}.adapters.sqlite.schema",
        f"{LIGHTS}.application.ports.X",
    }
