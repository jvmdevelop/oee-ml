"""Локальный классификатор текста: TF-IDF (символьные n-граммы) + логистическая регрессия."""
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline

from app.ai.seed import SEED


@dataclass(frozen=True)
class Prediction:
    label: str
    confidence: float


class TextClassifier:
    def __init__(self, examples: list[tuple[str, str]] | None = None):
        self._examples = list(examples or SEED)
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
        proba = self._model.predict_proba([text])[0]
        i = proba.argmax()
        return Prediction(self._model.classes_[i], float(proba[i]))

    def learn(self, text: str, label: str) -> None:
        """Дообучение на решении мастера."""
        if text.strip():
            self._examples.append((text, label))
            self._model = self._fit()
