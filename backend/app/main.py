"""FastAPI: точка входа. Запуск: uv run uvicorn app.main:app --reload"""
import asyncio
import os
import secrets
import tempfile
from datetime import date
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[2] / ".env")

from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse, Response, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from sqlalchemy import delete  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.ai.service import CauseAdvisor  # noqa: E402
from app.api import schemas as s  # noqa: E402
from app.api.bus import EventBus  # noqa: E402
from app.api.service import BadCategory, ShiftService, StopNotFound  # noqa: E402
from app.emulator.tpa import DEFAULT_FOLDER, Emulator, build_timeline, live_shift_id  # noqa: E402
from app.ingest.csv_loader import PARSERS, NewEvent, append, import_folder  # noqa: E402
from app.ai.classifier import TextClassifier  # noqa: E402
from app.store.db import Event, EventType, make_session_factory  # noqa: E402
from app.store.projection import ShiftNotFound, list_shifts  # noqa: E402

DATA_DIR = Path(__file__).parents[2] / "data" / "teams"
DEMO_DATA = [DATA_DIR / "basic" / "S01", DATA_DIR / "advanced"]  # S01 + история станков S02–S10
FRONT_DIST = Path(__file__).parents[2] / "frontend" / "dist"  # собранный фронт (прод / docker)


def create_app(db_url: str | None = None, advisor: CauseAdvisor | None = None, seed_demo: bool = True) -> FastAPI:
    factory = make_session_factory(db_url)
    demo_mode = os.getenv("DEMO_MODE") == "1"
    ingest_token = os.getenv("INGEST_TOKEN", "")  # пусто -> вход сигналов открыт (разработка)
    exchange_token = os.getenv("EXCHANGE_TOKEN", "")  # обмен с 1С; пусто -> выгрузка открыта (только чтение)
    service = ShiftService(advisor or CauseAdvisor())
    bus = EventBus()
    service.advisor.on_ready = lambda key: bus.publish(*key, ["AI"])  # объяснение LLM готово
    emulators: set[asyncio.Task] = set()

    def ingest(session: Session, events: list[NewEvent], source: str) -> int:
        """Единая точка записи живых событий: журнал + уведомление экранов."""
        added = append(session, events, source)
        by_shift: dict[tuple[str, str], list[str]] = {}
        for e in events:
            by_shift.setdefault((e.machine_id, e.shift_id), []).append(str(e.type))
        for (m, sh), types in by_shift.items():
            bus.publish(m, sh, types)
        return added

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if seed_demo:
            with factory() as db:
                for folder in DEMO_DATA:
                    if folder.exists():
                        import_folder(db, folder)  # идемпотентно
        yield

    app = FastAPI(title="OEE ТПА — разбор смены", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    def db():
        with factory() as session:
            yield session

    @app.get("/api/health")
    def health():
        return {"ok": True, "llm": service.advisor.llm.enabled, "model": service.advisor.llm.model, "demo": demo_mode}

    @app.get("/api/shifts", response_model=list[s.ShiftSummary])
    def shifts(session: Session = Depends(db)):
        return service.summaries(session)

    @app.get("/api/analytics", response_model=s.AnalyticsOut)
    def analytics_view(session: Session = Depends(db)):
        return service.analytics(session)

    @app.get("/api/shifts/{machine_id}/{shift_id}", response_model=s.ShiftView)
    def shift(machine_id: str, shift_id: str, session: Session = Depends(db)):
        try:
            return service.view(session, machine_id, shift_id)
        except ShiftNotFound as e:
            raise HTTPException(404, f"смена не найдена: {e}")

    @app.post("/api/shifts/{machine_id}/{shift_id}/stops/{stop_id}/decision", response_model=s.ShiftView)
    def decide(machine_id: str, shift_id: str, stop_id: str, body: s.DecisionIn, session: Session = Depends(db)):
        try:
            view = service.decide(session, machine_id, shift_id, stop_id, body)
            bus.publish(machine_id, shift_id, ["DECISION"])
            return view
        except BadCategory as e:
            raise HTTPException(422, f"неизвестная категория: {e}")
        except (ShiftNotFound, StopNotFound) as e:
            raise HTTPException(404, f"не найдено: {e}")

    def require_exchange(authorization: str = Header(default="")):
        if exchange_token and not secrets.compare_digest(authorization, f"Bearer {exchange_token}"):
            raise HTTPException(401, "нужен токен: Authorization: Bearer <EXCHANGE_TOKEN>")

    @app.get("/api/1c/downtime", response_model=s.Downtime1COut, dependencies=[Depends(require_exchange)],
             tags=["1С"], summary="Простои по причинам для 1С:ERP")
    def downtime_1c(date_from: date, date_to: date, confirmed_only: bool = False, session: Session = Depends(db)):
        """Простои за период (даты смен). Ключ записи `id` стабилен: 1С обновляет запись при повторной загрузке.
        `confirmed_only=true` — только подтверждённые мастером. Код обработки 1С — `integration/1c/`."""
        if date_from > date_to:
            raise HTTPException(422, "date_from позже date_to")
        return service.downtime_1c(session, date_from.isoformat(), date_to.isoformat(), confirmed_only)

    @app.get("/api/shifts/{machine_id}/{shift_id}/export.csv")
    def export(machine_id: str, shift_id: str, session: Session = Depends(db)):
        try:
            body = service.export_stops_csv(session, machine_id, shift_id)
        except ShiftNotFound as e:
            raise HTTPException(404, f"смена не найдена: {e}")
        return Response(body, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{machine_id}_{shift_id}_stops.csv"'})

    @app.post("/api/import", response_model=s.ImportResult)
    async def import_csv(files: list[UploadFile], session: Session = Depends(db)):
        """Загрузка CSV в формате README (одна или несколько смен)."""
        allowed = {name for name, _ in PARSERS}
        with tempfile.TemporaryDirectory() as tmp:
            for f in files:
                name = Path(f.filename or "").name
                if name not in allowed:
                    raise HTTPException(422, f"неизвестный файл: {name}; ожидаются {sorted(allowed)}")
                (Path(tmp) / name).write_bytes(await f.read())
            try:
                added = import_folder(session, Path(tmp))
            except (KeyError, ValueError) as e:
                raise HTTPException(422, f"ошибка формата: {e}")
        return s.ImportResult(added=added, shifts=[f"{m}/{sh}" for m, sh in list_shifts(session)])

    @app.post("/api/demo/reset")
    def demo_reset(session: Session = Depends(db)):
        """Публичное демо: вернуть исходные данные (решения мастера и эмулятор удаляются)."""
        if not demo_mode:
            raise HTTPException(404, "доступно только в демо-режиме")
        session.execute(delete(Event).where(Event.source.in_(["ui", "emulator"])))
        session.commit()
        service.advisor.clf = TextClassifier()  # забыть дообучение на демо-решениях
        for m, sh in list_shifts(session):
            bus.publish(m, sh, ["RESET"])
        return {"ok": True}

    machine_types = {t.value for t in EventType} - {EventType.DECISION}

    def require_token(authorization: str = Header(default="")):
        """Вход сигналов станков: `Authorization: Bearer <INGEST_TOKEN>`."""
        if ingest_token and not secrets.compare_digest(authorization, f"Bearer {ingest_token}"):
            raise HTTPException(401, "нужен токен: Authorization: Bearer <INGEST_TOKEN>")

    @app.post("/api/events", dependencies=[Depends(require_token)])
    async def events(body: s.EventsIn, session: Session = Depends(db)):
        """Вход для сбора сигналов со станков (эмулятор, OPC UA/MQTT-шлюз на пилоте)."""
        bad = {e.type for e in body.events} - machine_types
        if bad:
            raise HTTPException(422, f"недопустимые типы: {sorted(bad)}")
        evs = [NewEvent(e.machine_id, e.shift_id, EventType(e.type), e.ts, e.record_id, e.ts_end, e.payload)
               for e in body.events]
        return {"added": ingest(session, evs, body.source)}

    @app.get("/api/stream")
    async def stream():
        return StreamingResponse(bus.subscribe(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/emulator/start")
    async def emulator_start(body: s.EmulatorStart):
        shift = live_shift_id(DEFAULT_FOLDER.name)

        async def sink(batch: list[NewEvent]) -> None:
            with factory() as session:
                ingest(session, batch, "emulator")

        timeline = build_timeline(DEFAULT_FOLDER, shift)
        emu = Emulator(timeline, sink, body.speed)
        task = asyncio.create_task(emu.run())
        emulators.add(task)  # держим ссылку, иначе задачу соберёт GC
        task.add_done_callback(emulators.discard)
        await asyncio.wait_for(emu.started.wait(), timeout=5)  # смена уже видна в списке
        return {"machine_id": timeline[0].event.machine_id, "shift_id": shift, "events": len(timeline)}

    if FRONT_DIST.exists():  # один процесс отдаёт и API, и интерфейс
        app.mount("/assets", StaticFiles(directory=FRONT_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (FRONT_DIST / path).resolve()
            if path and f.is_file() and FRONT_DIST.resolve() in f.parents:  # favicon и др. файлы сборки
                return FileResponse(f)
            return FileResponse(FRONT_DIST / "index.html")

    return app


app = create_app()
