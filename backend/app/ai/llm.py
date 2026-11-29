"""LLM через build.nvidia.com (OpenAI-совместимый API). Нет ключа / сети -> None."""
import json
import logging
import os
import re
from dataclasses import dataclass
from functools import lru_cache

from openai import OpenAI

from app.ai.resolver import Suggestion
from app.domain.stops import CATEGORIES

log = logging.getLogger(__name__)

BASE_URL = "https://integrate.api.nvidia.com/v1"
SYSTEM = (
    "Ты помогаешь мастеру смены разобрать остановку термопластавтомата. "
    f"Категории: {', '.join(CATEGORIES)}. "
    "Даны сообщение станка и заметка мастера. Заметка мастера обычно уточняет причину. "
    "Если записи противоречат друг другу или причина не названа, needs_clarification=true "
    "и задай мастеру один короткий уточняющий вопрос. "
    'Ответь только JSON: {"category": "...", "confidence": 0..1, "needs_clarification": bool, '
    '"explanation": "1-2 предложения по-русски", "question": "... или пустая строка"}'
)


@dataclass(frozen=True)
class LlmAnswer:
    category: str
    confidence: float
    needs_clarification: bool
    explanation: str
    question: str
    model: str


class LlmExplainer:
    def __init__(self, api_key: str | None = None, model: str | None = None, timeout: float = 20):
        self.api_key = api_key or os.getenv("NVIDIA_API_KEY", "")
        self.model = model or os.getenv("NVIDIA_MODEL", "meta/llama-3.3-70b-instruct")
        self._client = OpenAI(base_url=BASE_URL, api_key=self.api_key, timeout=timeout) if self.api_key else None
        self.ask = lru_cache(maxsize=1024)(self._ask)  # одинаковые пары текстов не спрашиваем дважды

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def _ask(self, machine_text: str, master_text: str, hint: str) -> LlmAnswer | None:
        if not self._client:
            return None
        user = f"Сообщение станка: {machine_text or '—'}\nЗаметка мастера: {master_text or '—'}\nПодсказка классификатора: {hint}"
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
                temperature=0,
                max_tokens=300,
            )
            return parse(resp.choices[0].message.content or "", self.model)
        except Exception as e:  # сеть, ключ, формат — работаем без LLM
            log.warning("LLM недоступна: %s", e)
            return None


def parse(text: str, model: str) -> LlmAnswer | None:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if d.get("category") not in CATEGORIES:
        return None
    return LlmAnswer(
        category=d["category"],
        confidence=float(d.get("confidence", 0.5)),
        needs_clarification=bool(d.get("needs_clarification", False)),
        explanation=str(d.get("explanation", "")),
        question=str(d.get("question", "")),
        model=model,
    )


def hint(s: Suggestion) -> str:
    return f"{s.category}, причина={s.reason}"
