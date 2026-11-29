"""Сценарий демо из кейса через API."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.ai.llm import LlmExplainer
from app.ai.service import CauseAdvisor
from app.main import create_app

ADV = Path(__file__).parents[2] / "data" / "teams" / "advanced"


@pytest.fixture
def client(tmp_path):
    app = create_app(f"sqlite:///{tmp_path}/t.db", CauseAdvisor(llm=LlmExplainer(api_key="")))
    with TestClient(app) as c:
        yield c


def test_demo_scenario_s01(client):
    v = client.get("/api/shifts/TPA-01/S01").json()
    assert round(v["oee"]["oee"], 2) == 0.76
    assert v["output"] == {"target_good": 1500, "good": 1368, "shortfall": 132, "rejected": 72,
                           "total": 1440, "theoretical_max": 1800}
    d0 = v["stops"][0]
    assert d0["record_id"] == "S01-D0" and d0["minutes"] == 30
    assert d0["ai"]["category"] == "поломка" and d0["machine"] and d0["master"]
    assert v["minutes_by_category"]["поломка"] == 30

    # мастер меняет категорию -> 30 мин переходят, простой 50, OEE 76 %
    v2 = client.post("/api/shifts/TPA-01/S01/stops/S01-D0/decision",
                     json={"category": "иное", "user": "Иванов"}).json()
    assert v2["minutes_by_category"]["поломка"] == 0
    assert v2["minutes_by_category"]["иное"] == 30
    assert sum(v2["minutes_by_category"].values()) == 50
    assert round(v2["oee"]["oee"], 2) == 0.76
    st = v2["stops"][0]
    assert st["confirmed"] and st["decision"]["user"] == "Иванов" and len(st["history"]) == 1

    # решение сохранено: повторное чтение
    assert client.get("/api/shifts/TPA-01/S01").json()["stops"][0]["category"] == "иное"


def test_bad_inputs(client):
    assert client.post("/api/shifts/TPA-01/S01/stops/S01-D0/decision", json={"category": "x"}).status_code == 422
    assert client.post("/api/shifts/TPA-01/S01/stops/NOPE/decision", json={"category": "иное"}).status_code == 404
    assert client.get("/api/shifts/TPA-09/S99").status_code == 404


def test_import_and_export(tmp_path):
    app = create_app(f"sqlite:///{tmp_path}/i.db", CauseAdvisor(llm=LlmExplainer(api_key="")), seed_demo=False)
    with TestClient(app) as client:
        _import_and_export(client)


def _import_and_export(client):
    assert client.get("/api/shifts").json() == []
    client.post("/api/import", files=[("files", (p.name, p.read_bytes(), "text/csv"))
                                      for p in (ADV.parent / "basic" / "S01").glob("*.csv")])
    files = [("files", (p.name, p.read_bytes(), "text/csv")) for p in ADV.glob("*.csv")]
    r = client.post("/api/import", files=files).json()
    assert r["added"] > 0 and len(r["shifts"]) == 10
    assert len(client.get("/api/shifts").json()) == 10
    csv_text = client.get("/api/shifts/TPA-01/S01/export.csv").text
    assert "S01-D0" in csv_text and "поломка" in csv_text


def test_demo_reset(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    app = create_app(f"sqlite:///{tmp_path}/d.db", CauseAdvisor(llm=LlmExplainer(api_key="")))
    with TestClient(app) as c:
        c.post("/api/shifts/TPA-01/S01/stops/S01-D0/decision", json={"category": "иное"})
        assert c.get("/api/shifts/TPA-01/S01").json()["stops"][0]["confirmed"]
        assert c.post("/api/demo/reset").json()["ok"]
        v = c.get("/api/shifts/TPA-01/S01").json()
        assert not v["stops"][0]["confirmed"] and v["summary"]["open_stops"] == 2


def test_demo_reset_disabled_by_default(client):
    assert client.post("/api/demo/reset").status_code == 404


def test_conflict_has_hypothesis(client):
    """S04 13:38: станок — защита гидронасоса, мастер — ожидание материала -> гипотеза с доводами."""
    st = next(x for x in client.get("/api/shifts/TPA-02/S04").json()["stops"] if x["record_id"] == "S04-D2")
    ai = st["ai"]
    assert ai["reason"] == "conflict" and ai["needs_clarification"]
    assert ai["hypothesis"]["category"] == "ожидание сырья" == ai["category"]
    assert ai["hypothesis"]["alternative"] == "поломка"
    assert len(ai["hypothesis"]["evidence"]) >= 3
    ok = next(x for x in client.get("/api/shifts/TPA-01/S01").json()["stops"])
    assert ok["ai"]["hypothesis"] is None


def test_events_require_token(tmp_path, monkeypatch):
    monkeypatch.setenv("INGEST_TOKEN", "s3cret")
    app = create_app(f"sqlite:///{tmp_path}/tok.db", CauseAdvisor(llm=LlmExplainer(api_key="")), seed_demo=False)
    body = {"source": "opcua", "events": [{"machine_id": "TPA-09", "shift_id": "X1", "type": "STATE",
            "ts": "2026-12-07T09:40:00+05:00", "ts_end": "2026-12-07T10:10:00+05:00",
            "record_id": "X1-ST-1", "payload": {"state": "STOP"}}]}
    with TestClient(app) as c:
        assert c.post("/api/events", json=body).status_code == 401
        assert c.post("/api/events", json=body, headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert c.post("/api/events", json=body, headers={"Authorization": "Bearer s3cret"}).status_code == 200
