"""Обмен с 1С: выгрузка простоев (контракт) и чтение сменного задания через OData."""
import pytest
from fastapi.testclient import TestClient

from app.ai.llm import LlmExplainer
from app.ai.service import CauseAdvisor
from app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("EXCHANGE_TOKEN", raising=False)
    with TestClient(create_app(f"sqlite:///{tmp_path}/c.db", CauseAdvisor(llm=LlmExplainer(api_key="")))) as c:
        yield c


def test_downtime_s01(client):
    r = client.get("/api/1c/downtime", params={"date_from": "2026-11-01", "date_to": "2026-11-01"}).json()
    s01 = [x for x in r["items"] if x["shift_id"] == "S01"]
    assert [(x["id"], x["minutes"], x["reason_code"]) for x in s01] == [
        ("TPA-01/S01/S01-D0", 30, "BREAKDOWN"), ("TPA-01/S01/S01-D2", 20, "MATERIAL")]
    assert sum(x["minutes"] for x in s01) == 50 and s01[0]["lost_pieces"] == 120
    assert not s01[0]["confirmed"] and s01[0]["start"].startswith("2026-11-01T09:40:00+05:00")
    assert {x["date"] for x in r["items"]} == {"2026-11-01"}  # период по дате смены


def test_downtime_confirmed_only_and_decision(client):
    q = {"date_from": "2026-11-01", "date_to": "2026-11-05", "confirmed_only": True}
    assert client.get("/api/1c/downtime", params=q).json()["items"] == []
    client.post("/api/shifts/TPA-01/S01/stops/S01-D0/decision", json={"category": "иное", "user": "Иванов", "comment": "проверка"})
    items = client.get("/api/1c/downtime", params=q).json()["items"]
    assert len(items) == 1 and items[0]["reason_code"] == "OTHER" and items[0]["confirmed_by"] == "Иванов"


def test_downtime_bad_period_and_token(client, tmp_path, monkeypatch):
    assert client.get("/api/1c/downtime", params={"date_from": "2026-11-05", "date_to": "2026-11-01"}).status_code == 422
    monkeypatch.setenv("EXCHANGE_TOKEN", "t1")
    app = create_app(f"sqlite:///{tmp_path}/t.db", CauseAdvisor(llm=LlmExplainer(api_key="")), seed_demo=False)
    with TestClient(app) as c:
        q = {"date_from": "2026-11-01", "date_to": "2026-11-01"}
        assert c.get("/api/1c/downtime", params=q).status_code == 401
        assert c.get("/api/1c/downtime", params=q, headers={"Authorization": "Bearer t1"}).status_code == 200


def test_odata_plan_to_events(monkeypatch, client):
    import json
    from datetime import timedelta, timezone
    from pathlib import Path

    import httpx

    from app.ingest import odata

    root = Path(__file__).parents[2]
    sample = json.loads((Path(__file__).parent / "data" / "odata_plan_sample.json").read_text(encoding="utf-8"))
    m = odata.PlanMapping.load(root / "integration" / "1c" / "odata_plan_mapping.example.json")

    seen = {}

    def fake_get(url, params=None, auth=None, timeout=None):
        seen.update(url=url, params=params, auth=auth)
        return httpx.Response(200, json=sample, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", fake_get)
    rows = odata.fetch("https://erp.example/base/odata/standard.odata/", m, "oe2", "pw")
    assert seen["url"].endswith("/standard.odata/Document_СменноеЗаданиеТПА")
    assert seen["params"] == {"$format": "json", "$filter": "Posted eq true"} and seen["auth"] == ("oe2", "pw")

    events = odata.rows_to_events(rows, m, timezone(timedelta(hours=5)))
    assert [(e.machine_id, e.shift_id) for e in events] == [("TPA-01", "S11"), ("TPA-02", "S12")]
    assert events[0].ts.isoformat() == "2026-12-07T08:00:00+05:00"
    assert events[0].payload == {"product": "Корпус", "planned_seconds": 27000, "ideal_cycle_s": 30.0,
                                 "active_cavities": 2, "target_good": 1500}

    # тем же путём, что шлюз станков: план из 1С появляется в списке смен
    r = client.post("/api/events", json={"source": "1c", "events": [odata.to_json(e) for e in events]})
    assert r.status_code == 200
    assert {"S11", "S12"} <= {x["shift_id"] for x in client.get("/api/shifts").json()}
    assert client.get("/api/analytics").json()["shifts"] == 10  # смена только с планом не искажает итоги
    assert client.get("/api/shifts/TPA-01/S11").status_code == 200


def test_odata_missing_field_is_named():
    from datetime import timezone

    from app.ingest.odata import PlanMapping, rows_to_events

    m = PlanMapping("X", {f: f for f in ("machine_id", "shift_id", "product", "start", "end", "ideal_cycle_s",
                                         "active_cavities", "target_good")}, defaults={"active_cavities": 2})
    row = {"machine_id": "T", "shift_id": "S", "product": "P", "start": "2026-12-07T08:00:00",
           "end": "2026-12-07T16:00:00", "ideal_cycle_s": 30}
    with pytest.raises(ValueError, match="target_good"):
        rows_to_events([row], m, timezone.utc)
    row["target_good"] = 10
    e = rows_to_events([row], m, timezone.utc)[0]
    assert e.payload["active_cavities"] == 2 and e.payload["planned_seconds"] == 8 * 3600
