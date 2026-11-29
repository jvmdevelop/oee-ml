"""Аналитика по всем сменам: Парето в изделиях, деньги только по введённым ценам."""
import pytest
from fastapi.testclient import TestClient

from app.ai.llm import LlmExplainer
from app.ai.service import CauseAdvisor
from app.domain.analytics import parse_prices
from app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("PIECE_PRICES", raising=False)
    with TestClient(create_app(f"sqlite:///{tmp_path}/a.db", CauseAdvisor(llm=LlmExplainer(api_key="")))) as c:
        yield c


def test_parse_prices():
    assert parse_prices("Корпус=120; Крышка = 45,5;мусор;X=abc") == {"корпус": 120.0, "крышка": 45.5}
    assert parse_prices("") == {}


def test_analytics_without_prices(client):
    a = client.get("/api/analytics").json()
    assert a["shifts"] == 10 and [m["machine_id"] for m in a["machines"]] == ["TPA-01", "TPA-02"]
    assert a["money"] is None and a["missing_prices"]  # цены не заданы -> денег нет
    assert all(c["money"] is None for c in a["pareto"])
    pcs = [c["pieces"] for c in a["pareto"]]
    assert pcs == sorted(pcs, reverse=True) and abs(sum(pcs) - a["lost_pieces"]) < 1e-6
    s01 = next(p for p in a["machines"][0]["shifts"] if p["shift_id"] == "S01")
    assert round(s01["oee"], 2) == 0.76 and s01["good"] == 1368


def test_analytics_with_prices(tmp_path, monkeypatch):
    monkeypatch.setenv("PIECE_PRICES", "Корпус=100;Крышка=10")
    with TestClient(create_app(f"sqlite:///{tmp_path}/p.db", CauseAdvisor(llm=LlmExplainer(api_key="")))) as c:
        a = c.get("/api/analytics").json()
    assert a["missing_prices"] == [] and a["money"] > 0
    assert abs(sum(x["money"] for x in a["pareto"]) - a["money"]) < 1e-6
