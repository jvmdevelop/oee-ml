"""Журнал событий -> ShiftData (проекция смены)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import Cycle, Decision, Message, Note, Quality, ShiftData, ShiftPlan, StateInterval
from app.store.db import Event, EventType


class ShiftNotFound(LookupError):
    pass


def load_shift(session: Session, machine_id: str, shift_id: str, with_cycles: bool = True) -> ShiftData:
    """with_cycles=False — без событий циклов (их сотни): для истории остановок станка."""
    q = select(Event).where(Event.machine_id == machine_id, Event.shift_id == shift_id)
    if not with_cycles:
        q = q.where(Event.type != EventType.CYCLE)
    events = session.scalars(q.order_by(Event.ts, Event.id)).all()

    plan_ev = next((e for e in events if e.type == EventType.SHIFT_PLAN), None)
    if plan_ev is None:
        raise ShiftNotFound(f"{machine_id}/{shift_id}")

    data = ShiftData(plan=ShiftPlan(machine_id, shift_id, start=plan_ev.ts, end=plan_ev.ts_end, **plan_ev.payload))

    # живой поток: открытый интервал (ts_end=None) закрывается событием с тем же record_id
    closed = {e.source_record_id for e in events if e.type == EventType.STATE and e.ts_end is not None}
    now = max((t for e in events if e.type not in (EventType.SHIFT_PLAN, EventType.QUALITY)
               for t in (e.ts, e.ts_end) if t), default=plan_ev.ts)
    data.now = now

    for e in events:
        p = e.payload
        match e.type:
            case EventType.STATE if e.ts_end is None:
                rid = p.get("record_id", e.source_record_id)
                if rid not in closed:
                    data.states.append(StateInterval(rid, e.ts, max(now, e.ts), p["state"]))
            case EventType.STATE:
                data.states.append(StateInterval(e.source_record_id, e.ts, e.ts_end, p["state"]))
            case EventType.MESSAGE:
                data.messages.append(Message(e.source_record_id, e.ts, p["text"]))
            case EventType.NOTE:
                data.notes.append(Note(e.source_record_id, e.ts, e.ts_end, p["text"]))
            case EventType.CYCLE:
                data.cycles.append(Cycle(p["cycle_no"], e.ts, p["duration_s"], p["produced"]))
            case EventType.QUALITY:
                data.quality = Quality(p["scope"], p["produced"], p["rejected"])
            case EventType.DECISION:
                data.decisions.append(
                    Decision(p["stop_record_id"], p["category"], p.get("user", ""), e.ts, p.get("comment", ""))
                )
    return data


def list_shifts(session: Session) -> list[tuple[str, str]]:
    rows = session.execute(
        select(Event.machine_id, Event.shift_id).where(Event.type == EventType.SHIFT_PLAN).order_by(Event.ts)
    ).all()
    return [tuple(r) for r in rows]
