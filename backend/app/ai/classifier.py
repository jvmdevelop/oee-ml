"""Локальный классификатор текста: TF-IDF (символьные n-граммы) + логистическая регрессия."""
import threading
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline

from app.ai.seed import SEED


@dataclass(frozen=True)
class Prediction:
    label: str
    confidence: float


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


class TextClassifier:
    def __init__(self, examples: list[tuple[str, str]] | None = None, refit_delay_s: float = 30):
        self._base = list(examples or SEED)
        self._memory: dict[str, tuple[str, str]] = {}  # норм. текст -> (текст, метка); последнее решение главнее
        self._pending: dict[str, tuple[str, int]] = {}  # неожиданная метка ждёт повтора: норм. текст -> (метка, раз)
        self._refit_delay_s = refit_delay_s
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()
        self._model = self._fit(self._examples)

    @property
    def _examples(self) -> list[tuple[str, str]]:
        return self._base + list(self._memory.values())

    @staticmethod
    def _fit(examples: list[tuple[str, str]]) -> Pipeline:
        texts, labels = zip(*examples)
        model = make_pipeline(
            TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), lowercase=True, sublinear_tf=True),
            LogisticRegression(C=10, max_iter=2000),
        )
        return model.fit(texts, labels)

    def predict(self, text: str) -> Prediction | None:
        if not text.strip():
            return None
        if (hit := self._memory.get(_norm(text))) is not None:
            return Prediction(hit[1], 1.0)
        proba = self._model.predict_proba([text])[0]
        i = proba.argmax()
        return Prediction(self._model.classes_[i], float(proba[i]))

    CONFIRMATIONS = 2  # столько одинаковых решений нужно для неожиданной метки

    def learn(self, text: str, label: str, expected: bool = True) -> bool:
        """Решение мастера -> пример. -> True, если принят в модель.
        expected=False (метка не совпала ни с одним сигналом) -> ждёт повтора: одно случайное нажатие модель не портит.
        Повторное решение по той же фразе заменяет прежнее. Модель переобучается отложенно
        (правки за refit_delay_s объединяются — запрос мастера не ждёт обучения)."""
        if not text.strip():
            return False
        key = _norm(text)
        with self._lock:
            if not expected and self._memory.get(key, ("", ""))[1] != label:
                prev, n = self._pending.get(key, ("", 0))
                n = n + 1 if prev == label else 1
                if n < self.CONFIRMATIONS:
                    self._pending[key] = (label, n)
                    return False
            self._pending.pop(key, None)
            self._memory[key] = (text, label)
            if self._timer is None:
                self._timer = threading.Timer(self._refit_delay_s, self._refit)
                self._timer.daemon = True
                self._timer.start()
        return True

    def _refit(self) -> None:
        with self._lock:
            self._timer = None
            examples = self._examples  # снимок под блокировкой
        self._model = self._fit(examples)  # атомарная замена ссылки
