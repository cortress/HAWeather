import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
DATA = pathlib.Path(__file__).parent / "data"


@pytest.fixture
def load():
    """Echte Antworten für Innsbruck (Beispielort)."""
    return lambda name: json.loads((DATA / f"{name}.json").read_text())


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield
