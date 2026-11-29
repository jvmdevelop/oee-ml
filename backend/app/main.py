"""FastAPI: точка входа. Запуск: uv run uvicorn app.main:app --reload"""
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[2] / ".env")

from fastapi import Depends, FastAPI, HTTPException, UploadFile  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import Response  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.ai.service import CauseAdvisor  # noqa: E402
from app.api import schemas as s  # noqa: E402
from app.api.service import BadCategory, ShiftService, StopNotFound  # noqa: E402
from app.ingest.csv_loader import PARSERS, import_folder  # noqa: E402
from app.store.db import make_session_factory  # noqa: E402
from app.store.projection import ShiftNotFound, list_shifts  # noqa: E402

DEMO_DATA = Path(__file__).parents[2] / "data" / "teams" / "basic" / "S01"


def create_app(db_url: str | None = None, advisor: CauseAdvisor | None = None, seed_demo: bool = True) -> FastAPI:
    factory = make_session_factory(db_url)
    service = ShiftService(advisor or CauseAdvisor())

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if seed_demo and DEMO_DATA.exists():
            with factory() as db:
                import_folder(db, DEMO_DATA)  # идемпотентно
        yield

    app = FastAPI(title="OEE ТПА — разбор смены", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    def db():
        with factory() as session:
            yield session

    @app.get("/api/health")
    def health():
        return {"ok": True, "llm": service.advisor.llm.enabled, "model": service.advisor.llm.model}

    @app.get("/api/shifts", response_model=list[s.ShiftSummary])
    def shifts(session: Session = Depends(db)):
        return service.summaries(session)

    @app.get("/api/shifts/{machine_id}/{shift_id}", response_model=s.ShiftView)
    def shift(machine_id: str, shift_id: str, session: Session = Depends(db)):
        try:
            return service.view(session, machine_id, shift_id)
        except ShiftNotFound as e:
            raise HTTPException(404, f"смена не найдена: {e}")

    @app.post("/api/shifts/{machine_id}/{shift_id}/stops/{stop_id}/decision", response_model=s.ShiftView)
    def decide(machine_id: str, shift_id: str, stop_id: str, body: s.DecisionIn, session: Session = Depends(db)):
        try:
            return service.decide(session, machine_id, shift_id, stop_id, body)
        except BadCategory as e:
            raise HTTPException(422, f"неизвестная категория: {e}")
        except (ShiftNotFound, StopNotFound) as e:
            raise HTTPException(404, f"не найдено: {e}")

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

    return app


app = create_app()
