"""Фасад ИИ: классификатор (всегда, мгновенно) + LLM (если доступна; в фоне) -> подсказка по остановке."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Lock
from typing import Callable, Hashable

from app.ai.classifier import TextClassifier
from app.ai.llm import LlmExplainer, hint
from app.ai.resolver import Suggestion, resolve, template_explanation
from app.domain.stops import Stop


class CauseAdvisor:
    def __init__(self, clf: TextClassifier | None = None, llm: LlmExplainer | None = None,
                 on_ready: Callable[[Hashable], None] | None = None):
        self.clf = clf or TextClassifier()
        self.llm = llm or LlmExplainer()
        self.on_ready = on_ready  # LLM ответила -> уведомить экран (SSE)
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="llm")
        self._pending: set[Hashable] = set()
        self._lock = Lock()

    def _background(self, key: Hashable, call: Callable[[], object], notify_key: Hashable | None) -> None:
        """Запрос к LLM в фоне; готово -> on_ready(notify_key) (экран перечитает данные по SSE)."""
        with self._lock:
            if key in self._pending:
                return
            self._pending.add(key)

        def job():
            try:
                ans = call()
            finally:
                with self._lock:
                    self._pending.discard(key)
            if ans is not None and self.on_ready and notify_key is not None:
                self.on_ready(notify_key)

        self._pool.submit(job)

    def base_category(self, stop: Stop) -> str:
        """Категория без LLM: решение мастера, иначе классификатор. Для истории станка."""
        return stop.decision.category if stop.decision else resolve(self.clf, stop.machine_text, stop.master_text).category

    def suggest(self, stop: Stop, notify_key: Hashable | None = None, wait: bool = False,
                context: str = "") -> tuple[Suggestion, str]:
        """-> (подсказка, уточняющий вопрос или ''). Без wait не блокирует: LLM считается в фоне."""
        base = resolve(self.clf, stop.machine_text, stop.master_text)
        ans, pending = None, False
        if self.llm.enabled:
            args = (stop.machine_text, stop.master_text, hint(base), context)
            ans = self.llm.ask(*args) if wait else self.llm.peek(self.llm.stop_key(*args))
            if ans is None and not wait:
                self._background(self.llm.stop_key(*args), lambda: self.llm.ask(*args), notify_key)
                pending = True
        if ans is None:
            question = "Уточните причину остановки." if base.needs_clarification else ""
            return replace(base, explanation=template_explanation(base), llm_pending=pending), question
        return (
            replace(
                base,
                category=ans.category,
                confidence=ans.confidence,
                # противоречие, найденное правилами, LLM снять не может
                needs_clarification=base.needs_clarification or ans.needs_clarification,
                explanation=ans.explanation,
                source=f"llm:{ans.model}",
            ),
            ans.question or ("Уточните причину остановки." if base.needs_clarification else ""),
        )

    def learn(self, stop: Stop, category: str) -> None:
        """Решение мастера -> пример для классификатора (по заметке: она уточняет причину)."""
        # дообучение в фоне: ответ мастеру не ждёт переобучения модели
        self._pool.submit(self.clf.learn, stop.master_text or stop.machine_text, category)
