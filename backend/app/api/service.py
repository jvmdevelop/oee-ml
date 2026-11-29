"""Сценарии: собрать экран смены, принять решение мастера, выгрузить для 1С."""
import csv
import io
import os
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.ai.service import CauseAdvisor
from app.api import schemas as s
from app.domain.oee import compute
from app.domain.stops import CATEGORIES, Stop, match_stops, minutes_by_category
from app.ingest.csv_loader import NewEvent, append
from app.store.db import EventType
from app.store.projection import list_shifts, load_shift

LOCAL_TZ = timezone(timedelta(hours=int(os.getenv("PLANT_UTC_OFFSET", "5"))))  # Казахстан: UTC+5


class StopNotFound(LookupError):
    pass


class BadCategory(ValueError):
    pass


def _l(t: datetime | None) -> datetime | None:
    return t.astimezone(LOCAL_TZ) if t else t


def _decision(d) -> s.DecisionOut:
    return s.DecisionOut(category=d.category, user=d.user, time=_l(d.time), comment=d.comment)


class ShiftService:
    def __init__(self, advisor: CauseAdvisor):
        self.advisor = advisor

    def _stop_out(self, st: Stop, key: tuple[str, str]) -> s.StopOut:
        sug, question = self.advisor.suggest(st, notify_key=key)
        return s.StopOut(
            record_id=st.record_id,
            start=_l(st.interval.start),
            end=_l(st.interval.end),
            minutes=st.minutes,
            machine=[s.RecordOut(record_id=m.record_id, start=_l(m.time), text=m.text) for m in st.messages],
            master=[
                s.RecordOut(record_id=n.note.record_id, start=_l(n.note.start), end=_l(n.note.end), text=n.note.text)
                for n in st.notes
            ],
            ai=s.AiOut(
                category=sug.category,
                confidence=round(sug.confidence, 3),
                needs_clarification=sug.needs_clarification,
                reason=sug.reason,
                explanation=sug.explanation,
                question=question,
                source=sug.source,
                llm_pending=sug.llm_pending,
                machine_label=sug.machine.label if sug.machine else None,
                master_label=sug.master.label if sug.master else None,
            ),
            decision=_decision(st.decision) if st.decision else None,
            history=[_decision(d) for d in st.history],
            category=st.decision.category if st.decision else sug.category,
            confirmed=st.decision is not None,
        )

    def view(self, session: Session, machine_id: str, shift_id: str) -> s.ShiftView:
        data = load_shift(session, machine_id, shift_id)
        r = compute(data)
        raw_stops = match_stops(data)
        stops = [self._stop_out(st, (machine_id, shift_id)) for st in raw_stops]
        p = data.plan
        return s.ShiftView(
            summary=s.ShiftSummary(
                machine_id=p.machine_id, shift_id=p.shift_id, product=p.product,
                start=_l(p.start), end=_l(p.end), oee=r.oee, shortfall=r.shortfall,
                coverage=r.coverage, open_stops=sum(not x.confirmed for x in stops), in_progress=data.in_progress,
            ),
            output=s.Output(
                target_good=r.target_good, good=r.good, shortfall=r.shortfall,
                rejected=r.rejected, total=r.total, theoretical_max=r.theoretical_max,
            ),
            oee=s.Oee(availability=r.availability, performance=r.performance, quality=r.quality, oee=r.oee),
            times=s.Times(
                planned_min=r.planned_s / 60, run_min=r.run_s / 60, stop_min=r.stop_s / 60,
                no_signal_min=r.no_signal_s / 60, coverage=r.coverage,
            ),
            losses=s.Losses(availability=r.losses.availability, performance=r.losses.performance, quality=r.losses.quality),
            states=[s.StateOut(record_id=x.record_id, start=_l(x.start), end=_l(x.end), state=x.state) for x in data.states],
            stops=stops,
            minutes_by_category=minutes_by_category(raw_stops, {x.record_id: x.category for x in stops}),
            categories=list(CATEGORIES),
        )

    def summaries(self, session: Session) -> list[s.ShiftSummary]:
        return [self.view(session, m, sh).summary for m, sh in list_shifts(session)]

    def decide(self, session: Session, machine_id: str, shift_id: str, stop_id: str, d: s.DecisionIn) -> s.ShiftView:
        if d.category not in CATEGORIES:
            raise BadCategory(d.category)
        stop = next((x for x in match_stops(load_shift(session, machine_id, shift_id)) if x.record_id == stop_id), None)
        if stop is None:
            raise StopNotFound(stop_id)
        now = datetime.now(timezone.utc)
        append(
            session,
            [NewEvent(machine_id, shift_id, EventType.DECISION, now, f"DEC-{uuid.uuid4()}",
                      payload={"stop_record_id": stop_id, "category": d.category, "user": d.user, "comment": d.comment})],
            source="ui",
        )
        self.advisor.learn(stop, d.category)
        return self.view(session, machine_id, shift_id)

    def export_stops_csv(self, session: Session, machine_id: str, shift_id: str) -> str:
        """Выгрузка простоев (формат для обработки загрузки в 1С:ERP)."""
        v = self.view(session, machine_id, shift_id)
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(["machine_id", "shift_id", "stop_id", "start", "end", "minutes", "category", "confirmed", "user", "comment"])
        for x in v.stops:
            w.writerow([
                machine_id, shift_id, x.record_id, x.start.isoformat(), x.end.isoformat(), f"{x.minutes:g}",
                x.category, int(x.confirmed), x.decision.user if x.decision else "", x.decision.comment if x.decision else "",
            ])
        return "﻿" + buf.getvalue()  # BOM для Excel / 1С
