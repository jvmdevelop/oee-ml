"""Единый журнал событий (append-only). Все источники: CSV, эмулятор, 1С, мастер."""
import os
from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import JSON, DateTime, Index, String, TypeDecorator, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class EventType(StrEnum):
    SHIFT_PLAN = "SHIFT_PLAN"  # сменное задание
    BREAK_PLANNED = "BREAK_PLANNED"  # плановый перерыв
    STATE = "STATE"  # RUN / STOP / BREAK / NO_SIGNAL
    MESSAGE = "MESSAGE"  # сообщение контроллера
    NOTE = "NOTE"  # заметка мастера
    CYCLE = "CYCLE"  # завершён цикл
    QUALITY = "QUALITY"  # сводка ОТК
    DECISION = "DECISION"  # решение мастера по причине остановки


class UtcDateTime(TypeDecorator):
    """Хранит UTC, отдаёт aware datetime (SQLite теряет смещение)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(timezone.utc).replace(tzinfo=None) if value else value

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=timezone.utc) if value else value


class Base(DeclarativeBase):
    pass


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    machine_id: Mapped[str] = mapped_column(String(32))
    shift_id: Mapped[str] = mapped_column(String(32))
    type: Mapped[str] = mapped_column(String(16))
    ts: Mapped[datetime] = mapped_column(UtcDateTime)  # момент или начало интервала
    ts_end: Mapped[datetime | None] = mapped_column(UtcDateTime)
    source: Mapped[str] = mapped_column(String(16))  # csv | emulator | 1c | ui
    source_record_id: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    ingested_at: Mapped[datetime] = mapped_column(
        UtcDateTime, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        UniqueConstraint("source", "source_record_id", name="uq_source_record"),  # идемпотентный импорт
        Index("ix_events_shift", "machine_id", "shift_id", "type", "ts"),
    )


def make_session_factory(url: str | None = None) -> sessionmaker[Session]:
    url = url or os.getenv("DATABASE_URL", "sqlite:///./oee.db")
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)
