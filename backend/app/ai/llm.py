"""LLM через build.nvidia.com (OpenAI-совместимый API). Нет ключа / сети -> None."""
import json
import logging
import os
import re
from dataclasses import dataclass
from threading import Lock
from typing import Callable, Hashable, TypeVar

T = TypeVar("T")

from openai import OpenAI

from app.domain.stops import CATEGORIES

log = logging.getLogger(__name__)

BASE_URL = "https://integrate.api.nvidia.com/v1"
SYSTEM = (
    "Ты помогаешь мастеру смены разобрать остановку термопластавтомата. "
    f"Категории: {', '.join(CATEGORIES)}. "
    "Даны сообщение станка, заметка мастера и история этого станка. Заметка мастера обычно уточняет причину. "
    "Если записи противоречат друг другу или причина не названа, needs_clarification=true "
    "и задай мастеру один короткий уточняющий вопрос. "
    "explanation: 1–2 коротких предложения — что делать мастеру. "
    "Если в истории станка причина повторяется — начни с этого (например: «3-й раз за 5 смен») и предложи системное действие: "
    "поломка — заявка механикам / внеплановое ТО узла; ожидание сырья — сообщить снабжению / складу о сбоях подвоза; "
    "переналадка — сверить с планом переналадок; иное — кому передать вопрос. "
    "Если случай единственный — короткое действие на сейчас. Не пересказывай записи станка и мастера. "
    "Если дано противоречие с гипотезой и доводами — в explanation опиши вероятную цепочку событий "
    "(что было причиной, что следствием) и что проверить мастеру; спорь с гипотезой только опираясь на доводы. "
    'Ответь только JSON: {"category": "...", "confidence": 0..1, "needs_clarification": bool, '
    '"explanation": "...", "question": "... или пустая строка"}. '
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
        self.api_key = os.getenv("NVIDIA_API_KEY", "") if api_key is None else api_key  # "" — LLM выключена
        self.model = model or os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
        self._client = OpenAI(base_url=BASE_URL, api_key=self.api_key, timeout=timeout) if self.api_key else None
        self._cache: dict[Hashable, object] = {}  # одинаковые запросы не повторяем
        self._lock = Lock()

    def peek(self, key: Hashable):
        """Ответ из кэша без запроса."""
        return self._cache.get(key)

    def run(self, key: Hashable, call: Callable[[], T | None]) -> T | None:
        if (hit := self._cache.get(key)) is not None:
            return hit  # type: ignore[return-value]
        ans = call()
        if ans is not None:  # ошибки не кэшируем: повторим позже
            with self._lock:
                self._cache[key] = ans
        return ans

    @staticmethod
    def stop_key(machine_text: str, master_text: str, context: str = "") -> tuple:
        return ("stop", machine_text, master_text, context)

    def ask(self, machine_text: str, master_text: str, context: str = "") -> "LlmAnswer | None":
        """Независимое мнение: ответ классификатора в запрос не передаётся."""
        return self.run(self.stop_key(machine_text, master_text, context),
                        lambda: self._ask(machine_text, master_text, context))

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def _complete(self, messages: list[dict]) -> str:
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0,
            max_tokens=1500,  # запас для рассуждающих моделей
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},  # короткий ответ без рассуждения
        )
        return resp.choices[0].message.content or ""

    def _ask(self, machine_text: str, master_text: str, context: str = "") -> LlmAnswer | None:
        if not self._client:
            return None
        user = (f"Сообщение станка: {machine_text or '—'}\nЗаметка мастера: {master_text or '—'}\n"
                f"История станка: {context or 'нет данных'}")
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
        try:
            for _ in range(2):  # вторая попытка — если категория вне списка
                text = self._complete(messages)
                if ans := parse(text, self.model):
                    return ans
                log.warning("LLM: ответ не разобран: %.200s", text)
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

