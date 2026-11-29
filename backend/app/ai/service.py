"""Фасад ИИ: классификатор (всегда, мгновенно) + LLM (если доступна; в фоне) -> подсказка по остановке."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Lock
from typing import Callable, Hashable

from app.ai.classifier import TextClassifier
from app.ai import hypothesis
from app.ai.llm import LlmExplainer
from app.ai.resolver import MIN_CONFIDENCE, Suggestion, resolve, template_explanation
from app.ai.seed import UNCLEAR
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

    @staticmethod
    def _coverage(stop: Stop) -> float:
        sec = stop.interval.seconds
        return sum(n.overlap_s for n in stop.notes) / sec if sec else 0.0

    def suggest(self, stop: Stop, notify_key: Hashable | None = None, wait: bool = False,
                context: str = "", past: list[tuple[str, str]] = ()) -> tuple[Suggestion, str]:
        """-> (подсказка, уточняющий вопрос или ''). Без wait не блокирует: LLM считается в фоне.
        past: (сообщение станка, подтверждённая категория) прошлых остановок станка — довод для гипотезы."""
        base = resolve(self.clf, stop.machine_text, stop.master_text)
        if base.reason == "conflict":  # доводы — код; LLM получает их и пишет цепочку событий
            hyp = hypothesis.build(base.machine.label, base.master.label, stop.machine_text, stop.master_text,
                                   self._coverage(stop), past)
            base = replace(base, category=hyp.category, hypothesis=hyp)
            context = f"{context}\n{hyp.text}" if context else hyp.text
        ans, pending = None, False
        if self.llm.enabled:
            args = (stop.machine_text, stop.master_text, context)
            ans = self.llm.ask(*args) if wait else self.llm.peek(self.llm.stop_key(*args))
            if ans is None and not wait:
                self._background(self.llm.stop_key(*args), lambda: self.llm.ask(*args), notify_key)
                pending = True
        if ans is None:
            question = "Уточните причину остановки." if base.needs_clarification else ""
            return replace(base, explanation=template_explanation(base), llm_pending=pending), question
        # два независимых мнения: расходятся -> решает мастер
        disagree = ans.category != base.category
        clarify = base.needs_clarification or ans.needs_clarification or disagree
        explanation = ans.explanation
        if disagree:
            explanation = (f"Классификатор → «{base.category}», LLM → «{ans.category}»: мнения расходятся. "
                           + explanation)
        return (
            replace(
                base,
                # категорию ставит классификатор + правила: на отложенном наборе точнее LLM (97% vs 83%)
                confidence=min(ans.confidence, base.confidence) if disagree else max(ans.confidence, base.confidence),
                # противоречие, найденное правилами, LLM снять не может
                needs_clarification=clarify,
                explanation=explanation,
                source=f"llm:{ans.model}",
            ),
            ans.question or ("Уточните причину остановки." if clarify else ""),
        )

    def learn(self, stop: Stop, category: str) -> bool:
        """Решение мастера -> пример для классификатора (по заметке: она уточняет причину). -> принят ли.
        Фраза без причины («подробностей нет») не учится; метка вопреки обоим сигналам ждёт повтора."""
        text = stop.master_text or stop.machine_text
        signals = [p for p in (self.clf.predict(stop.machine_text), self.clf.predict(stop.master_text)) if p]
        own = self.clf.predict(text)
        if own and own.label == UNCLEAR and own.confidence >= MIN_CONFIDENCE:  # уверенно «причины нет»
            return False
        return self.clf.learn(text, category, expected=any(p.label == category for p in signals))
