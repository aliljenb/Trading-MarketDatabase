import ast
from pathlib import Path

import pytest

import market_database.api
from market_database.application.sync_run import enums
from market_database.domain.sync_run import value_objects

API_FILES = sorted(Path(market_database.api.__path__[0]).rglob("*.py"))


@pytest.mark.parametrize("name", enums.__all__)
def test_each_name_is_the_domain_class(name: str) -> None:
    assert getattr(enums, name) is getattr(value_objects, name)


def test_every_enum_the_entrypoints_use_is_exported() -> None:
    assert set(enums.__all__) == {"SyncRunState", "SyncRunTrigger"}


def test_no_api_module_imports_the_domain() -> None:
    assert API_FILES
    offenders = []
    for path in API_FILES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                names = [node.module or "", *(f"{node.module}.{a.name}" for a in node.names)]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                continue
            if any(f"{name}.".startswith("market_database.domain.") for name in names):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []
