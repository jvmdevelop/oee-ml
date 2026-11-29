from pathlib import Path

import pytest

from app.domain.stops import match_stops, minutes_by_category
from app.ingest.csv_loader import import_folder
from app.store.db import make_session_factory
from app.store.projection import list_shifts, load_shift

DATA = Path(__file__).parents[2] / "data" / "teams"


@pytest.fixture(scope="module")
def session():
    s = make_session_factory("sqlite://")()
    import_folder(s, DATA / "basic" / "S01")
    import_folder(s, DATA / "advanced")
    return s


def test_s01_stop_0940_matches_message_and_note(session):
    stops = match_stops(load_shift(session, "TPA-01", "S01"))
    assert [s.record_id for s in stops] == ["S01-D0", "S01-D2"]
    d0 = stops[0]
    assert d0.minutes == 30  # по STOP, не по заметке (29 мин)
    assert d0.machine_text == "Зафиксировано падение давления в контуре"
    assert d0.master_text.startswith("Устранили течь")
    assert stops[1].minutes == 20


def test_minutes_by_category_move_keeps_total(session):
    stops = match_stops(load_shift(session, "TPA-01", "S01"))
    before = minutes_by_category(stops, {"S01-D0": "поломка", "S01-D2": "ожидание сырья"})
    after = minutes_by_category(stops, {"S01-D0": "иное", "S01-D2": "ожидание сырья"})
    assert before["поломка"] == 30 and after["поломка"] == 0 and after["иное"] == 30
    assert sum(before.values()) == sum(after.values()) == 50


def test_every_stop_has_both_records(session):
    for m, s in list_shifts(session):
        for stop in match_stops(load_shift(session, m, s)):
            assert stop.messages and stop.notes, (m, s, stop.record_id)
