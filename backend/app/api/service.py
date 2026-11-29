"""Сценарии: собрать экран смены, принять решение мастера, выгрузить для 1С."""
import csv
import io
import os
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.ai.service import CauseAdvisor
from app.api import schemas as s
from app.domain import analytics
from app.domain.cycles import slow_series
from app.domain.insight import PastStop, StopFact, find_repeat, shift_insight
from app.domain.oee import compute
from app.domain.stops import CATEGORIES, CATEGORY_CODES, Stop, match_stops, minutes_by_category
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

    def _machine_history(self, session: Session, machine_id: str) -> tuple[list[PastStop], int]:
        """Все остановки станка по сменам (категория без LLM). Для повторяемости причин."""
        shifts = [sh for m, sh in list_shifts(session) if m == machine_id]
        past = []
        for sh in shifts:
            for st in match_stops(load_shift(session, machine_id, sh, with_cycles=False)):
                past.append(PastStop(sh, st.record_id, st.interval.start, st.minutes, self.advisor.base_category(st),
                                     st.machine_text, st.decision is not None))
        return past, len(shifts)

    def _stop_out(self, st: Stop, key: tuple[str, str], history: list[PastStop], shifts_total: int) -> s.StopOut:
        repeat = find_repeat(self.advisor.base_category(st), history, shifts_total)
        context = repeat.text if repeat else f"за {shifts_total} смен этого станка такая причина — единственный случай"
        past = [(p.machine_text, p.category) for p in history if p.decided and p.record_id != st.record_id]
        sug, question = self.advisor.suggest(st, notify_key=key, context=context, past=past)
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
                hypothesis=s.HypothesisOut(
                    category=sug.hypothesis.category, alternative=sug.hypothesis.alternative,
                    evidence=[s.EvidenceOut(text=e.text, supports=e.supports) for e in sug.hypothesis.evidence],
                ) if sug.hypothesis else None,
            ),
            decision=_decision(st.decision) if st.decision else None,
            history=[_decision(d) for d in st.history],
            category=st.decision.category if st.decision else sug.category,
            confirmed=st.decision is not None,
            repeat=s.RepeatOut(category=repeat.category, count=repeat.count, shifts=repeat.shifts,
                               total_minutes=repeat.total_minutes, shifts_total=repeat.shifts_total) if repeat else None,
        )

    def view(self, session: Session, machine_id: str, shift_id: str) -> s.ShiftView:
        data = load_shift(session, machine_id, shift_id)
        r = compute(data)
        raw_stops = match_stops(data)
        history, shifts_total = self._machine_history(session, machine_id)
        stops = [self._stop_out(st, (machine_id, shift_id), history, shifts_total) for st in raw_stops]
        p = data.plan
        slow = slow_series(data)
        ins = shift_insight(r, [StopFact(x.interval.start, x.minutes, o.category) for x, o in zip(raw_stops, stops)],
                            p.ideal_s_per_piece, lambda t: _l(t).strftime("%H:%M"), slow)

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
            insight=s.InsightOut(text=ins.text, pending=False),  # итог — только код: цифры не должны ошибаться
            slow=[s.SlowOut(start=_l(x.start), end=_l(x.end), cycles=x.cycles, avg_cycle_s=x.avg_cycle_s,
                            ideal_cycle_s=x.ideal_cycle_s, lost_pieces=round(x.lost_pieces, 1)) for x in slow],
        )

    def summaries(self, session: Session) -> list[s.ShiftSummary]:
        """Лёгкая сводка для списка смен: без ИИ и истории станка."""
        out = []
        for m, sh in list_shifts(session):
            data = load_shift(session, m, sh)
            r, p = compute(data), data.plan
            out.append(s.ShiftSummary(
                machine_id=m, shift_id=sh, product=p.product, start=_l(p.start), end=_l(p.end), oee=r.oee,
                shortfall=r.shortfall, coverage=r.coverage, in_progress=data.in_progress,
                open_stops=sum(st.decision is None for st in match_stops(data)),
            ))
        return out

    def analytics(self, session: Session) -> s.AnalyticsOut:
        """Все смены: OEE станков, Парето потерь; деньги — по ценам из PIECE_PRICES (нет цены -> только штуки)."""
        facts = []
        for m, sh in list_shifts(session):
            data = load_shift(session, m, sh)
            if data.in_progress or not data.states:
                continue  # идущая смена или только план (из 1С, работы ещё нет) исказят итоги
            stops = match_stops(data)
            facts.append(analytics.ShiftFacts(
                m, sh, data.plan.product, data.plan.start, compute(data), data.plan.ideal_s_per_piece,
                minutes_by_category(stops, {st.record_id: self.advisor.base_category(st) for st in stops}),
            ))
        a = analytics.build(facts, analytics.parse_prices(os.getenv("PIECE_PRICES", "")), os.getenv("CURRENCY", "₸"))
        return s.AnalyticsOut(
            shifts=a.shifts, lost_pieces=a.lost_pieces, money=a.money, currency=a.currency,
            missing_prices=a.missing_prices,
            machines=[s.MachineOut(
                machine_id=x.machine_id, oee=x.oee, lost_pieces=x.lost_pieces, shortfall=x.shortfall,
                shifts=[s.ShiftPointOut(shift_id=p.shift_id, start=_l(p.start), oee=p.oee, good=p.good,
                                        target_good=p.target_good) for p in x.shifts],
            ) for x in a.machines],
            pareto=[s.CauseOut(name=c.name, pieces=c.pieces, minutes=c.minutes, money=c.money) for c in a.pareto],
        )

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

    def downtime_1c(self, session: Session, date_from: str, date_to: str, confirmed_only: bool = False) -> s.Downtime1COut:
        """Простои за период [date_from, date_to] (даты смен, местное время) — контракт обмена с 1С:ERP.
        Без LLM: категория — решение мастера или классификатор."""
        items = []
        for m, sh in list_shifts(session):
            data = load_shift(session, m, sh, with_cycles=False)
            day = _l(data.plan.start).date().isoformat()
            if not (date_from <= day <= date_to) or data.in_progress:
                continue
            for st in match_stops(data):
                if confirmed_only and st.decision is None:
                    continue
                cat = self.advisor.base_category(st)
                items.append(s.Downtime1C(
                    id=f"{m}/{sh}/{st.record_id}", machine_id=m, shift_id=sh, product=data.plan.product, date=day,
                    start=_l(st.interval.start), end=_l(st.interval.end), minutes=st.minutes,
                    lost_pieces=round(st.minutes * 60 / data.plan.ideal_s_per_piece, 1),
                    reason=cat, reason_code=CATEGORY_CODES[cat], confirmed=st.decision is not None,
                    confirmed_by=st.decision.user if st.decision else "", comment=st.decision.comment if st.decision else "",
                ))
        items.sort(key=lambda x: x.start)
        return s.Downtime1COut(generated_at=_l(datetime.now(timezone.utc)), date_from=date_from, date_to=date_to, items=items)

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
