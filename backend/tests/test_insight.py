"""Повторяемость причин на станке и итог смены."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.ai.llm import LlmExplainer
from app.ai.service import CauseAdvisor
from app.main import create_app

DATA = Path(__file__).parents[2] / "data" / "teams"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db = tmp_path_factory.mktemp("db") / "t.db"
    app = create_app(f"sqlite:///{db}", CauseAdvisor(llm=LlmExplainer(api_key="")))
    with TestClient(app) as c:
        files = [("files", (p.name, p.read_bytes(), "text/csv")) for p in (DATA / "advanced").glob("*.csv")]
        c.post("/api/import", files=files)
        yield c


def test_repeat_breakdown_on_tpa01(client):
    v = client.get("/api/shifts/TPA-01/S01").json()
    d0 = v["stops"][0]
    assert d0["repeat"]["category"] == "поломка"
    assert d0["repeat"]["shifts"] == ["S01", "S05", "S07"]  # падение давления повторяется
    assert d0["repeat"]["shifts_total"] == 5


def test_shift_insight_offline_template(client):
    v = client.get("/api/shifts/TPA-01/S01").json()
    text = v["insight"]["text"]
    assert not v["insight"]["pending"]
    assert "132" in text and "поломка" in text and "09:40" in text
