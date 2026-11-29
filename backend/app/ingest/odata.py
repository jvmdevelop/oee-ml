"""Сменное задание из 1С:ERP через стандартный OData-интерфейс (REST, только чтение).

1С публикуется на веб-сервере, OData включается в конфигураторе — код в 1С не нужен.
Имена набора и реквизитов зависят от конфигурации -> задаются файлом сопоставления (JSON),
пример: integration/1c/odata_plan_mapping.example.json. Сверяются с конфигурацией заказчика на пилоте.

uv run python -m app.ingest.odata --odata https://erp/base/odata/standard.odata \
    --map ../integration/1c/odata_plan_mapping.example.json --api http://127.0.0.1:8000
"""
import argparse
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.ingest.csv_loader import NewEvent
from app.store.db import EventType

PLAN_FIELDS = ("machine_id", "shift_id", "product", "start", "end", "ideal_cycle_s", "active_cavities", "target_good")


@dataclass(frozen=True)
class PlanMapping:
    entity: str  # набор OData, например Document_<Имя>
    fields: dict[str, str]  # поле OE² -> реквизит 1С (planned_seconds — необязательно)
    defaults: dict = field(default_factory=dict)  # значения, которых нет в 1С (например, active_cavities)
    filter: str = ""  # $filter OData

    @classmethod
    def load(cls, path: Path) -> "PlanMapping":
        d = json.loads(path.read_text(encoding="utf-8"))
        return cls(d["entity"], d["fields"], d.get("defaults", {}), d.get("filter", ""))


def _time(v: str, tz: timezone) -> datetime:
    t = datetime.fromisoformat(v)
    return t if t.tzinfo else t.replace(tzinfo=tz)  # 1С отдаёт время без пояса -> пояс завода


def rows_to_events(rows: list[dict], m: PlanMapping, tz: timezone) -> list[NewEvent]:
    """Строки OData -> события SHIFT_PLAN. Строка без нужного реквизита -> ValueError с именем поля."""
    out = []
    for i, row in enumerate(rows):
        def get(name: str):
            col = m.fields.get(name)
            if col is not None and col in row and row[col] not in (None, ""):
                return row[col]
            if name in m.defaults:
                return m.defaults[name]
            raise ValueError(f"строка {i}: нет значения для «{name}» (реквизит 1С: {col or 'не задан'})")

        start, end = _time(get("start"), tz), _time(get("end"), tz)
        planned = int(get("planned_seconds")) if "planned_seconds" in m.fields or "planned_seconds" in m.defaults \
            else int((end - start).total_seconds())
        machine, shift = str(get("machine_id")), str(get("shift_id"))
        out.append(NewEvent(
            machine, shift, EventType.SHIFT_PLAN, start, f"{machine}-{shift}-PLAN", end,
            {
                "product": str(get("product")),
                "planned_seconds": planned,
                "ideal_cycle_s": float(get("ideal_cycle_s")),
                "active_cavities": int(get("active_cavities")),
                "target_good": int(get("target_good")),
            },
        ))
    return out


def fetch(odata_url: str, m: PlanMapping, user: str = "", password: str = "") -> list[dict]:
    """GET <odata>/<entity>?$format=json -> строки (поле value). Basic-авторизация пользователя 1С."""
    import httpx

    params = {"$format": "json"}
    if m.filter:
        params["$filter"] = m.filter
    r = httpx.get(f"{odata_url.rstrip('/')}/{m.entity}", params=params, auth=(user, password) if user else None, timeout=30)
    r.raise_for_status()
    return r.json()["value"]


def to_json(e: NewEvent) -> dict:
    return {"machine_id": e.machine_id, "shift_id": e.shift_id, "type": str(e.type), "ts": e.ts.isoformat(),
            "ts_end": e.ts_end.isoformat() if e.ts_end else None, "record_id": e.source_record_id, "payload": e.payload}


def main() -> None:
    import httpx

    ap = argparse.ArgumentParser(description="Сменное задание из 1С (OData) -> OE²")
    ap.add_argument("--odata", required=True, help="https://<сервер>/<база>/odata/standard.odata")
    ap.add_argument("--map", type=Path, required=True, help="файл сопоставления реквизитов (JSON)")
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--user", default=os.getenv("ODATA_USER", ""))
    ap.add_argument("--password", default=os.getenv("ODATA_PASSWORD", ""))
    ap.add_argument("--token", default=os.getenv("INGEST_TOKEN", ""))
    args = ap.parse_args()

    tz = timezone(timedelta(hours=int(os.getenv("PLANT_UTC_OFFSET", "5"))))
    m = PlanMapping.load(args.map)
    events = rows_to_events(fetch(args.odata, m, args.user, args.password), m, tz)
    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
    r = httpx.post(f"{args.api}/api/events", json={"source": "1c", "events": [to_json(e) for e in events]},
                   headers=headers, timeout=30)
    r.raise_for_status()
    print(f"сменных заданий: {len(events)}; ответ OE²: {r.json()}")


if __name__ == "__main__":
    main()
