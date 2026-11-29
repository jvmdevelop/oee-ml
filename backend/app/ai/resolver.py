"""Сведение двух сигналов (станок, мастер) в вероятную причину + флаг «уточните».

Правило кейса: заметка мастера уточняет причину -> при информативной заметке она главнее.
"""
from dataclasses import dataclass

from app.ai.classifier import Prediction, TextClassifier
from app.ai.hypothesis import Hypothesis
from app.ai.seed import UNCLEAR

MIN_CONFIDENCE = 0.35  # 5 классов: случайно = 0,2


@dataclass(frozen=True)
class Suggestion:
    category: str  # одна из CATEGORIES
    confidence: float
    needs_clarification: bool
    reason: str  # agree | note_refines | machine_only | conflict | no_info
    machine: Prediction | None
    master: Prediction | None
    explanation: str = ""
    source: str = "classifier"  # classifier | llm
    llm_pending: bool = False  # LLM считает в фоне
    hypothesis: Hypothesis | None = None  # при противоречии: гипотеза + доводы


def _informative(p: Prediction | None) -> bool:
    return p is not None and p.label != UNCLEAR and p.confidence >= MIN_CONFIDENCE


def resolve(clf: TextClassifier, machine_text: str, master_text: str) -> Suggestion:
    m, n = clf.predict(machine_text), clf.predict(master_text)
    mi, ni = _informative(m), _informative(n)

    if mi and ni and m.label == n.label:
        return Suggestion(n.label, max(m.confidence, n.confidence), False, "agree", m, n)
    if mi and ni:  # станок и мастер называют разные причины
        return Suggestion(n.label, n.confidence * 0.6, True, "conflict", m, n)
    if ni:
        return Suggestion(n.label, n.confidence, False, "note_refines", m, n)
    if mi:
        return Suggestion(m.label, m.confidence * 0.8, True, "machine_only", m, n)
    return Suggestion("иное", 0.0, True, "no_info", m, n)


REASON_TEXT = {
    "agree": "Станок и мастер указывают на одну причину.",
    "note_refines": "Сообщение станка общее; причину уточняет заметка мастера.",
    "machine_only": "Заметка мастера не называет причину; вывод только по сообщению станка.",
    "conflict": "Станок и мастер называют разные причины — нужна проверка.",
    "no_info": "Ни станок, ни мастер не называют причину.",
}


def template_explanation(s: Suggestion) -> str:
    parts = [REASON_TEXT[s.reason]]
    if s.machine:
        parts.append(f"Станок → «{s.machine.label}» ({s.machine.confidence:.0%}).")
    if s.master:
        parts.append(f"Мастер → «{s.master.label}» ({s.master.confidence:.0%}).")
    return " ".join(parts)
