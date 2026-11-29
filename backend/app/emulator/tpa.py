"""Эмулятор ТПА: воспроизводит смену из CSV в ускоренном времени и передаёт события по мере возникновения.

CLI:  uv run python -m app.emulator.tpa --speed 300 [--url http://127.0.0.1:8000] [--folder ../data/teams/basic/S01]
"""
import argparse
import asyncio
import os
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Awaitable, Callable

from app.ingest.csv_loader import NewEvent, read_folder
from app.store.db import EventType

DEFAULT_FOLDER = Path(__file__).parents[3] / "data" / "teams" / "basic" / "S01"

Sink = Callable[[list[NewEvent]], Awaitable[None]]


@dataclass(frozen=True)
class Emission:
    at: datetime  # момент, когда событие «возникает» на станке
    event: NewEvent


def build_timeline(folder: Path, live_shift_id: str) -> list[Emission]:
    """CSV -> события в порядке возникновения. Записи переименовываются в новую смену."""
    out: list[Emission] = []
    for ev in read_folder(folder):
        ev = replace(ev, shift_id=live_shift_id, source_record_id=f"{live_shift_id}:{ev.source_record_id}")
        match ev.type:
            case EventType.STATE:  # начало — открытый интервал, конец — закрытый
                out.append(Emission(ev.ts, replace(ev, ts_end=None, source_record_id=ev.source_record_id + ":open",
                                                   payload={**ev.payload, "record_id": ev.source_record_id})))
                out.append(Emission(ev.ts_end, ev))
            case EventType.NOTE:  # мастер пишет заметку после остановки
                out.append(Emission(ev.ts_end, ev))
            case EventType.QUALITY:  # сводка ОТК — в конце смены
                out.append(Emission(ev.ts, ev))
            case _:  # план, перерыв (известны заранее), сообщения, циклы
                out.append(Emission(ev.ts, ev))
    out.sort(key=lambda e: (e.at, e.event.type != EventType.SHIFT_PLAN))
    return out


class Emulator:
    def __init__(self, timeline: list[Emission], sink: Sink, speed: float = 300, tick_s: float = 0.25):
        self.timeline, self.sink, self.speed, self.tick_s = timeline, sink, speed, tick_s
        self.sent = 0
        self.started = asyncio.Event()  # первая пачка (план смены) записана

    async def run(self) -> None:
        if not self.timeline:
            return
        t0_sim, t0_real = self.timeline[0].at, time.monotonic()
        i = 0
        while i < len(self.timeline):
            sim_now = t0_sim.timestamp() + (time.monotonic() - t0_real) * self.speed
            batch = []
            while i < len(self.timeline) and self.timeline[i].at.timestamp() <= sim_now:
                batch.append(self.timeline[i].event)
                i += 1
            if batch:
                await self.sink(batch)
                self.sent += len(batch)
                self.started.set()
            await asyncio.sleep(self.tick_s)


def live_shift_id(base: str = "S01") -> str:
    return f"{base}-LIVE-{datetime.now():%H%M%S}"


def to_json(e: NewEvent) -> dict:
    return {
        "machine_id": e.machine_id, "shift_id": e.shift_id, "type": str(e.type),
        "ts": e.ts.isoformat(), "ts_end": e.ts_end.isoformat() if e.ts_end else None,
        "record_id": e.source_record_id, "payload": e.payload,
    }


def main() -> None:
    import httpx

    ap = argparse.ArgumentParser(description="Эмулятор ТПА")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--folder", type=Path, default=DEFAULT_FOLDER)
    ap.add_argument("--speed", type=float, default=300, help="ускорение (300 = смена 8 ч за ~1,6 мин)")
    ap.add_argument("--token", default=os.getenv("INGEST_TOKEN", ""), help="токен входа сигналов (INGEST_TOKEN)")
    args = ap.parse_args()

    shift = live_shift_id(args.folder.name)
    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
    client = httpx.AsyncClient(base_url=args.url, timeout=10, headers=headers)

    async def http_sink(batch: list[NewEvent]) -> None:
        r = await client.post("/api/events", json={"source": "emulator", "events": [to_json(e) for e in batch]})
        r.raise_for_status()
        last = batch[-1]
        print(f"{last.ts.strftime('%H:%M:%S')}  +{len(batch):3d}  {', '.join(sorted({str(e.type) for e in batch}))}")

    async def go():
        emu = Emulator(build_timeline(args.folder, shift), http_sink, args.speed)
        print(f"Смена {shift}: {len(emu.timeline)} событий, ускорение ×{args.speed:g}")
        await emu.run()
        await client.aclose()
        print(f"Готово: отправлено {emu.sent}")

    asyncio.run(go())


if __name__ == "__main__":
    main()
