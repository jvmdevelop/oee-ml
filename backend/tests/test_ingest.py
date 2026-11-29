from collections import Counter
from pathlib import Path

from sqlalchemy import select

from app.ingest.csv_loader import import_folder
from app.store.db import Event, make_session_factory

DATA = Path(__file__).parents[2] / "data" / "teams"


def test_import_s01_idempotent():
    session = make_session_factory("sqlite://")()
    assert import_folder(session, DATA / "basic" / "S01") > 0
    assert import_folder(session, DATA / "basic" / "S01") == 0  # повтор не дублирует

    types = Counter(e.type for e in session.scalars(select(Event)))
    assert types == {
        "SHIFT_PLAN": 1, "BREAK_PLANNED": 1, "STATE": 7,
        "MESSAGE": 2, "NOTE": 2, "CYCLE": 720, "QUALITY": 1,
    }


def test_import_advanced():
    session = make_session_factory("sqlite://")()
    import_folder(session, DATA / "advanced")
    shifts = session.scalars(select(Event.shift_id).where(Event.type == "SHIFT_PLAN")).all()
    assert len(shifts) == 9


def test_time_roundtrip_keeps_instant():
    from datetime import datetime
    session = make_session_factory("sqlite://")()
    import_folder(session, DATA / "basic" / "S01")
    stop = session.scalar(select(Event).where(Event.source_record_id == "S01-D0"))
    assert stop.ts == datetime.fromisoformat("2026-11-01T09:40:00+05:00")
    assert stop.payload == {"state": "STOP"}
