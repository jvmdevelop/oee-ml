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
        self._pending: set[tuple[str, str, str]] = set()
        self._lock = Lock()

    def _ask_background(self, args: tuple[str, str, str], notify_key: Hashable | None) -> None:
        with self._lock:
            if args in self._pending:
                return
            self._pending.add(args)

        def job():
            try:
                ans = self.llm.ask(*args)
            finally:
                with self._lock:
                    self._pending.discard(args)
            if ans is not None and self.on_ready and notify_key is not None:
                self.on_ready(notify_key)

        self._pool.submit(job)

    def suggest(self, stop: Stop, notify_key: Hashable | None = None, wait: bool = False) -> tuple[Suggestion, str]:
        """-> (подсказка, уточняющий вопрос или ''). Без wait не блокирует: LLM считается в фоне."""
        base = resolve(self.clf, stop.machine_text, stop.master_text)
        ans, pending = None, False
        if self.llm.enabled:
            args = (stop.machine_text, stop.master_text, hint(base))
            ans = self.llm.ask(*args) if wait else self.llm.peek(*args)
            if ans is None and not wait:
                self._ask_background(args, notify_key)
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
        self.clf.learn(stop.master_text or stop.machine_text, category)
