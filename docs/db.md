# Схема БД

Одна таблица `events` — журнал событий (append-only). Код: [`backend/app/store/db.py`](../backend/app/store/db.py).
Таблиц смен, остановок, OEE нет: они собираются из журнала при чтении (проекция — [`backend/app/store/projection.py`](../backend/app/store/projection.py)).

## Таблица `events`

| Поле | Тип | Что |
|---|---|---|
| `id` | int, PK | порядковый номер записи |
| `machine_id` | str(32) | станок: `TPA-01` |
| `shift_id` | str(32) | смена: `S01` |
| `type` | str(16) | тип события, см. ниже |
| `ts` | datetime (UTC) | момент события или начало интервала |
| `ts_end` | datetime (UTC), null | конец интервала `[ts, ts_end)`; null — момент или интервал ещё идёт |
| `source` | str(16) | откуда: `csv` · `emulator` · `opcua` · `1c` · `ui` |
| `source_record_id` | str(64) | id записи в источнике (`record_id` из CSV) |
| `payload` | JSON | данные события, см. ниже |
| `ingested_at` | datetime (UTC) | когда запись попала в систему |

Ограничения:
- `UNIQUE (source, source_record_id)` — повторный импорт того же CSV не создаёт дублей (`INSERT … ON CONFLICT DO NOTHING`).
- `INDEX (machine_id, shift_id, type, ts)` — смена читается одним запросом по индексу.

Время хранится в UTC (SQLite не хранит смещение), в API отдаётся в часовом поясе завода (`PLANT_UTC_OFFSET`, по умолчанию +05:00).

## Типы событий и `payload`

| `type` | Источник (CSV кейса) | Интервал | `payload` |
|---|---|---|---|
| `SHIFT_PLAN` | `shifts.csv` | начало–конец смены | `product`, `planned_seconds`, `ideal_cycle_s`, `active_cavities`, `target_good` |
| `BREAK_PLANNED` | `planned_breaks.csv` | да | — |
| `STATE` | `states.csv` | да | `state`: `RUN` · `STOP` · `BREAK` · `NO_SIGNAL` |
| `MESSAGE` | `messages.csv` | момент | `text` — сообщение контроллера |
| `NOTE` | `notes.csv` | да | `text` — заметка мастера |
| `CYCLE` | `cycles.csv` | момент (конец цикла) | `cycle_no`, `duration_s`, `produced` |
| `QUALITY` | `quality.csv` | момент (= конец смены) | `scope`, `produced`, `rejected` |
| `DECISION` | интерфейс мастера | момент | `stop_record_id`, `category`, `user`, `comment` |

## Связи

Внешних ключей нет: связи логические, по полям журнала.

```mermaid
erDiagram
    SHIFT_PLAN ||--o{ STATE : "machine_id + shift_id"
    SHIFT_PLAN ||--o{ BREAK_PLANNED : "machine_id + shift_id"
    SHIFT_PLAN ||--o{ MESSAGE : "machine_id + shift_id"
    SHIFT_PLAN ||--o{ NOTE : "machine_id + shift_id"
    SHIFT_PLAN ||--o{ CYCLE : "machine_id + shift_id"
    SHIFT_PLAN ||--o| QUALITY : "machine_id + shift_id"
    STATE ||--o{ DECISION : "source_record_id = payload.stop_record_id"
    STATE ||--o{ MESSAGE : "время внутри [ts, ts_end)"
    STATE ||--o{ NOTE : "интервалы пересекаются"
```

- **Смена** = все события с одной парой `(machine_id, shift_id)`; без `SHIFT_PLAN` смены нет.
- **Остановка** = `STATE` с `state = STOP`. К ней по времени подбираются сообщения станка и заметки мастера ([`domain/stops.py`](../backend/app/domain/stops.py)).
- **Решение мастера** = `DECISION`, ссылается на остановку через `payload.stop_record_id`. Решения не перезаписываются: действует последнее, прежние видны как история.
- **Живой поток** (эмулятор, шлюз): `STATE` приходит открытым (`ts_end = null`), потом — закрытым с тем же `record_id`.

## Что считается из журнала

| Показатель | Из каких событий | Код |
|---|---|---|
| Плановое время, цикл, план | `SHIFT_PLAN.payload` | `domain/oee.py` |
| Время работы / простоя | сумма длительностей `STATE` (`RUN` / `STOP`) | `domain/oee.py` |
| Выпуск, брак | `QUALITY.payload` (нет сводки — сумма `CYCLE.produced`) | `domain/oee.py` |
| Минуты по причинам | `STATE=STOP` × последний `DECISION` (нет решения — подсказка ИИ) | `domain/stops.py` |
| Медленные циклы | серии `CYCLE` с `duration_s` > `ideal_cycle_s` × `SLOW_FACTOR` | `domain/cycles.py` |
