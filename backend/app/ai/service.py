"""Фасад ИИ: классификатор (всегда) + LLM (если доступна) -> подсказка по остановке."""
from dataclasses import replace

from app.ai.classifier import TextClassifier
from app.ai.llm import LlmExplainer, hint
from app.ai.resolver import Suggestion, resolve, template_explanation
from app.domain.stops import Stop


class CauseAdvisor:
    def __init__(self, clf: TextClassifier | None = None, llm: LlmExplainer | None = None):
        self.clf = clf or TextClassifier()
        self.llm = llm or LlmExplainer()

    def suggest(self, stop: Stop) -> tuple[Suggestion, str]:
        """-> (подсказка, уточняющий вопрос или '')."""
        base = resolve(self.clf, stop.machine_text, stop.master_text)
        ans = self.llm.ask(stop.machine_text, stop.master_text, hint(base)) if self.llm.enabled else None
        if ans is None:
            question = "Уточните причину остановки." if base.needs_clarification else ""
            return replace(base, explanation=template_explanation(base)), question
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
