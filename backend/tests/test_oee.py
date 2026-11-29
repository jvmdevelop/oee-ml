"""Контрольный расчёт S01 из условия кейса."""
from pathlib import Path

import pytest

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


def test_s01_control_numbers(session):
    r = compute(load_shift(session, "TPA-01", "S01"))
    assert r.planned_s == 450 * 60
    assert r.run_s == 400 * 60
    assert r.stop_s == 50 * 60
    assert r.availability == pytest.approx(0.8889, abs=1e-4)
    assert r.performance == pytest.approx(0.90)
    assert r.quality == pytest.approx(0.95)
    assert r.oee == pytest.approx(0.76)
    assert (r.target_good, r.good, r.shortfall, r.rejected) == (1500, 1368, 132, 72)
    assert r.theoretical_max == 1800
    assert r.coverage == 1.0


def test_s01_losses_explain_gap_to_max(session):
    r = compute(load_shift(session, "TPA-01", "S01"))
    assert r.losses.availability == pytest.approx(200)  # 50 мин × 4 шт/мин
    assert r.losses.performance == pytest.approx(160)
    assert r.losses.quality == 72
    total_loss = r.losses.availability + r.losses.performance + r.losses.quality
    assert r.theoretical_max - total_loss == pytest.approx(r.good)


def test_all_shifts_compute(session):
    shifts = list_shifts(session)
    assert len(shifts) == 10
    for m, s in shifts:
        r = compute(load_shift(session, m, s))
        assert 0 < r.oee <= 1, (m, s)
