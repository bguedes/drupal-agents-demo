"""Règle des couches de server/ : une couche n'importe que des couches situées en dessous d'elle.

api -> agents -> tools -> knowledge -> core. La ligne de commande (server/cli.py) est un point d'entrée, au-dessus de tout.
"""
import ast
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parent.parent / "server"
LAYERS = ("core", "knowledge", "tools", "agents", "api")  # du bas vers le haut
ENTRY_POINTS = {"__init__.py", "cli.py"}


def imported_layers(source: str, package: tuple[str, ...]) -> set[str]:
    """Couches importées par un module du paquet donné, y compris par un import placé dans une fonction."""
    found = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            paths = [alias.name.split(".") for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = list(package[:len(package) - node.level + 1]) if node.level else []
            base += node.module.split(".") if node.module else []
            paths = [base + [alias.name] for alias in node.names]  # « from .. import agents » compte aussi
        else:
            continue
        found |= {p[1] for p in paths if p[0] == "server" and len(p) > 1}
    return found


MODULES = sorted(p for p in SERVER.rglob("*.py") if p.parent != SERVER)


@pytest.mark.parametrize("path", MODULES, ids=lambda p: p.relative_to(SERVER).as_posix())
def test_a_layer_only_imports_lower_layers(path):
    layer = path.relative_to(SERVER).parts[0]
    package = ("server", *path.relative_to(SERVER).parent.parts)
    allowed = set(LAYERS[:LAYERS.index(layer) + 1])
    forbidden = imported_layers(path.read_text(encoding="utf-8"), package) - allowed
    assert not forbidden, f"{layer} ne doit pas importer {', '.join(sorted(forbidden))}"


def test_every_module_belongs_to_a_layer():
    assert {p.name for p in SERVER.glob("*.py")} == ENTRY_POINTS
    assert {p.relative_to(SERVER).parts[0] for p in MODULES} == set(LAYERS)


@pytest.mark.parametrize("source", [
    "from ..agents import graph", "from ..agents.graph import build_graph", "from .. import agents",
    "import server.agents.graph", "from server.agents import graph", "def f():\n    from ..agents import graph"])
def test_the_check_sees_every_form_of_import(source):
    assert imported_layers(source, ("server", "core")) == {"agents"}
