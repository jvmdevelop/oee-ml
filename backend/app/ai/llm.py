"""LLM через build.nvidia.com (OpenAI-совместимый API). Нет ключа / сети -> None."""
import json
import logging
import os
import re
from dataclasses import dataclass
from threading import Lock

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
    '"explanation": "1-2 предложения по-русски", "question": "... или пустая строка"}. '
    f"Поле category — строго одно из значений: {' | '.join(CATEGORIES)}."
)
RETRY = f"Поле category недопустимо. Повтори JSON, category строго одно из: {' | '.join(CATEGORIES)}."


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
        self.model = model or os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
        self._client = OpenAI(base_url=BASE_URL, api_key=self.api_key, timeout=timeout) if self.api_key else None
        self._cache: dict[tuple[str, str, str], LlmAnswer] = {}  # одинаковые пары текстов не спрашиваем дважды
        self._lock = Lock()

    def peek(self, *args: str) -> LlmAnswer | None:
        """Ответ из кэша без запроса."""
        return self._cache.get(args)

    def ask(self, *args: str) -> LlmAnswer | None:
        if (hit := self._cache.get(args)) is not None:
            return hit
        ans = self._ask(*args)
        if ans is not None:  # ошибки не кэшируем: повторим позже
            with self._lock:
                self._cache[args] = ans
        return ans

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def _ask(self, machine_text: str, master_text: str, hint: str) -> LlmAnswer | None:
        if not self._client:
            return None
        user = f"Сообщение станка: {machine_text or '—'}\nЗаметка мастера: {master_text or '—'}\nПодсказка классификатора: {hint}"
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
        try:
            for _ in range(2):  # вторая попытка — если категория вне списка
                resp = self._client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0,
                    max_tokens=1500,  # запас для рассуждающих моделей
                    extra_body={"chat_template_kwargs": {"enable_thinking": False}},  # короткий ответ без рассуждения
                )
                text = resp.choices[0].message.content or ""
                if ans := parse(text, self.model):
                    return ans
                log.warning("LLM: ответ не разобран (finish=%s): %.200s", resp.choices[0].finish_reason, text)
                messages += [{"role": "assistant", "content": text}, {"role": "user", "content": RETRY}]
            return None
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
    d["category"] = str(d.get("category", "")).strip().lower()
    if d["category"] not in CATEGORIES:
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
