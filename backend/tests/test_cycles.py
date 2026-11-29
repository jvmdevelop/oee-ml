"""Замедленные циклы объясняют потерю производительности."""
from pathlib import Path

import pytest

from app.domain.cycles import slow_series
from app.domain.oee import compute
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


def test_s01_four_slow_series_explain_160(session):
    series = slow_series(load_shift(session, "TPA-01", "S01"))
    assert len(series) == 4
    assert all(x.cycles == 60 and x.avg_cycle_s == 40 and x.ideal_cycle_s == 30 for x in series)
    assert sum(x.lost_pieces for x in series) == pytest.approx(160)  # = потеря производительности OEE


def test_slow_series_match_performance_loss_everywhere(session):
    for m, s in list_shifts(session):
        data = load_shift(session, m, s)
        lost = sum(x.lost_pieces for x in slow_series(data))
        assert lost == pytest.approx(compute(data).losses.performance, abs=3), (m, s)
