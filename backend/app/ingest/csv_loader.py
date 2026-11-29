"""Импорт папки с CSV (формат README участников) в журнал событий."""
import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator

from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.store.db import Event, EventType

Row = dict[str, str]
CHUNK = 100  # лимит переменных SQLite


@dataclass
class NewEvent:
    machine_id: str
    shift_id: str
    type: EventType
    ts: datetime
    source_record_id: str
    ts_end: datetime | None = None
    payload: dict = field(default_factory=dict)


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s)


def _shift(r: Row) -> NewEvent:
    return NewEvent(
        r["machine_id"], r["shift_id"], EventType.SHIFT_PLAN, _t(r["start"]),
        f"{r['machine_id']}-{r['shift_id']}-PLAN", _t(r["end"]),
        {
            "product": r["product"],
            "planned_seconds": int(r["planned_seconds"]),
            "ideal_cycle_s": float(r["ideal_cycle_s"]),
            "active_cavities": int(r["active_cavities"]),
            "target_good": int(r["target_good"]),
        },
    )


def _break(r: Row) -> NewEvent:
    return NewEvent(
        r["machine_id"], r["shift_id"], EventType.BREAK_PLANNED, _t(r["start"]),
        f"{r['machine_id']}-{r['shift_id']}-BRK-{r['start']}", _t(r["end"]),
    )


def _state(r: Row) -> NewEvent:
    return NewEvent(
        r["machine_id"], r["shift_id"], EventType.STATE, _t(r["start"]),
        r["record_id"], _t(r["end"]), {"state": r["state"]},
    )


def _message(r: Row) -> NewEvent:
    return NewEvent(
        r["machine_id"], r["shift_id"], EventType.MESSAGE, _t(r["time"]),
        r["record_id"], payload={"text": r["message"]},
    )


def _note(r: Row) -> NewEvent:
    return NewEvent(
        r["machine_id"], r["shift_id"], EventType.NOTE, _t(r["start"]),
        r["record_id"], _t(r["end"]), {"text": r["comment"]},
    )


def _quality(r: Row) -> NewEvent:
    return NewEvent(
        r["machine_id"], r["shift_id"], EventType.QUALITY, None,  # type: ignore[arg-type]  # ставится в read_folder
        f"{r['machine_id']}-{r['shift_id']}-Q",
        payload={"scope": r["scope"], "produced": int(r["produced"]), "rejected": int(r["rejected"])},
    )


def _cycle(r: Row) -> NewEvent:
    return NewEvent(
        r["machine_id"], r["shift_id"], EventType.CYCLE, _t(r["end"]),
        f"{r['machine_id']}-{r['shift_id']}-C{r['cycle_no']}",
        payload={"cycle_no": int(r["cycle_no"]), "duration_s": float(r["duration_s"]), "produced": int(r["produced"])},
    )


# порядок важен: план смены первым (время сводки ОТК берём из него)
PARSERS: list[tuple[str, Callable[[Row], NewEvent]]] = [
    ("shifts.csv", _shift),
    ("planned_breaks.csv", _break),
    ("states.csv", _state),
    ("messages.csv", _message),
    ("notes.csv", _note),
    ("cycles.csv", _cycle),
    ("quality.csv", _quality),
]


def read_folder(folder: Path) -> Iterator[NewEvent]:
    shift_end: dict[tuple[str, str], datetime] = {}
    for name, parse in PARSERS:
        path = folder / name
        if not path.exists():
            continue
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                ev = parse(row)
                if ev.type is EventType.SHIFT_PLAN:
                    shift_end[(ev.machine_id, ev.shift_id)] = ev.ts_end
                if ev.type is EventType.QUALITY:
                    ev.ts = shift_end[(ev.machine_id, ev.shift_id)]  # сводка ОТК = конец смены; без плана — ошибка
                yield ev


def append(session: Session, events: list[NewEvent], source: str) -> int:
    """Пишет события; дубликаты (source, source_record_id) пропускает. Возвращает число новых."""
    if not events:
        return 0
    rows = [{**vars(e), "type": str(e.type), "source": source} for e in events]
    insert = postgresql.insert if session.bind.dialect.name == "postgresql" else sqlite.insert
    added = 0
    for i in range(0, len(rows), CHUNK):
        stmt = insert(Event).values(rows[i : i + CHUNK]).on_conflict_do_nothing(
            index_elements=["source", "source_record_id"]
        )
        added += session.execute(stmt).rowcount
    session.commit()
    return added


def import_folder(session: Session, folder: Path, source: str = "csv") -> int:
    return append(session, list(read_folder(folder)), source)
