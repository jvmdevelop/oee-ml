"""Шина уведомлений для SSE: какие смены изменились."""
import asyncio
import json


class EventBus:
    def __init__(self):
        self._subs: set[asyncio.Queue[str]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def publish(self, machine_id: str, shift_id: str, types: list[str]) -> None:
        """Потокобезопасно: можно вызывать из sync-эндпоинтов (пул потоков)."""
        if self._loop is None:
            return  # подписчиков ещё не было
        msg = json.dumps({"machine_id": machine_id, "shift_id": shift_id, "types": sorted(set(types))}, ensure_ascii=False)
        self._loop.call_soon_threadsafe(self._fanout, msg)

    def _fanout(self, msg: str) -> None:
        for q in list(self._subs):
            if q.qsize() < 100:  # медленный клиент не тормозит остальных
                q.put_nowait(msg)

    async def subscribe(self):
        self._loop = asyncio.get_running_loop()
        q: asyncio.Queue[str] = asyncio.Queue()
        self._subs.add(q)
        try:
            while True:
                try:
                    yield f"data: {await asyncio.wait_for(q.get(), timeout=15)}\n\n"
                except TimeoutError:
                    yield ": ping\n\n"  # держим соединение
        finally:
            self._subs.discard(q)
