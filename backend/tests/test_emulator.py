"""Эмулятор: порядок событий и итог совпадает с CSV-сменой."""
import asyncio
from pathlib import Path

import pytest

from app.domain.oee import compute
from app.emulator.tpa import Emulator, build_timeline
from app.ingest.csv_loader import append
from app.store.db import make_session_factory
from app.store.projection import load_shift

S01 = Path(__file__).parents[2] / "data" / "teams" / "basic" / "S01"


def test_timeline_ordered_and_open_intervals():
    tl = build_timeline(S01, "LIVE")
    assert tl[0].event.type == "SHIFT_PLAN"
    assert all(a.at <= b.at for a, b in zip(tl, tl[1:]))
    assert tl[-1].event.type == "QUALITY"


def test_mid_shift_projection_shows_open_stop():
    session = make_session_factory("sqlite://")()
    tl = build_timeline(S01, "LIVE")
    upto = [e.event for e in tl if e.at.hour * 60 + e.at.minute <= 9 * 60 + 50]  # 09:50 — идёт остановка
    append(session, upto, "emulator")
    data = load_shift(session, "TPA-01", "LIVE")
    assert data.in_progress
    stop = data.by_state("STOP")[-1]
    assert stop.record_id == "LIVE:S01-D0" and stop.end > stop.start


def test_full_replay_equals_csv():
    session = make_session_factory("sqlite://")()

    async def sink(batch):
        append(session, batch, "emulator")

    asyncio.run(Emulator(build_timeline(S01, "LIVE"), sink, speed=1e9, tick_s=0).run())
    r = compute(load_shift(session, "TPA-01", "LIVE"))
    assert r.oee == pytest.approx(0.76) and r.stop_s == 3000 and r.good == 1368
    assert not load_shift(session, "TPA-01", "LIVE").in_progress


def test_mid_shift_oee_uses_elapsed_time():
    session = make_session_factory("sqlite://")()
    tl = build_timeline(S01, "LIVE")
    append(session, [e.event for e in tl if e.at.hour < 9 or (e.at.hour == 9 and e.at.minute < 40)], "emulator")
    r = compute(load_shift(session, "TPA-01", "LIVE"))
    assert r.planned_s == pytest.approx(100 * 60, abs=30)  # 08:00–09:40, без остановок
    assert r.availability == pytest.approx(1.0, abs=0.01)
