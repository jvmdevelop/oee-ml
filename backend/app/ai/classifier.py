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
        self._examples = list(examples or SEED)
        self._memory: dict[str, str] = {}  # решения мастера по точной формулировке — сразу
        self._refit_delay_s = refit_delay_s
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()
        self._model = self._fit()

    def _fit(self) -> Pipeline:
        texts, labels = zip(*self._examples)
        model = make_pipeline(
            TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), lowercase=True, sublinear_tf=True),
            LogisticRegression(C=10, max_iter=2000),
        )
        return model.fit(texts, labels)

    def predict(self, text: str) -> Prediction | None:
        if not text.strip():
            return None
        if (label := self._memory.get(_norm(text))) is not None:
            return Prediction(label, 1.0)
        proba = self._model.predict_proba([text])[0]
        i = proba.argmax()
        return Prediction(self._model.classes_[i], float(proba[i]))

    def learn(self, text: str, label: str) -> None:
        """Решение мастера: точная формулировка запоминается сразу, модель переобучается отложенно
        (правки за refit_delay_s объединяются — запрос мастера не ждёт обучения)."""
        if not text.strip():
            return
        with self._lock:
            self._memory[_norm(text)] = label
            self._examples.append((text, label))
            if self._timer is None:
                self._timer = threading.Timer(self._refit_delay_s, self._refit)
                self._timer.daemon = True
                self._timer.start()

    def _refit(self) -> None:
        with self._lock:
            self._timer = None
        self._model = self._fit()  # атомарная замена ссылки
