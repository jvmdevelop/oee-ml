"""Оценка ИИ на отложенном наборе: эталон -> точность категории и флага «уточните».

Набор `tests/data/holdout.csv` размечен вручную и не пересекается с обучающим seed.
"""
import csv
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

HOLDOUT = Path(__file__).parents[2] / "tests" / "data" / "holdout.csv"


@dataclass(frozen=True)
class Case:
    machine: str
    master: str
    category: str
    clarify: bool


@dataclass
class Score:
    n: int = 0
    category: int = 0
    clarify: int = 0
    errors: list[tuple[Case, str, bool]] = field(default_factory=list)
    per_class: Counter = field(default_factory=Counter)  # верно по классу
    per_class_n: Counter = field(default_factory=Counter)

    @property
    def category_acc(self) -> float:
        return self.category / self.n if self.n else 0.0

    @property
    def clarify_acc(self) -> float:
        return self.clarify / self.n if self.n else 0.0


def load_holdout(path: Path = HOLDOUT) -> list[Case]:
    with path.open(encoding="utf-8-sig") as f:
        return [Case(r["machine"], r["master"], r["category"], r["clarify"] == "1") for r in csv.DictReader(f)]


Predict = Callable[[str, str], "tuple[str, bool] | None"]  # (станок, мастер) -> (категория, уточнить)


def evaluate(predict: Predict, cases: list[Case]) -> Score:
    s = Score()
    for c in cases:
        got = predict(c.machine, c.master)
        s.n += 1
        s.per_class_n[c.category] += 1
        if got is None:
            s.errors.append((c, "нет ответа", False))
            continue
        cat, clar = got
        ok = cat == c.category
        s.category += ok
        s.per_class[c.category] += ok
        s.clarify += clar == c.clarify
        if not ok or clar != c.clarify:
            s.errors.append((c, cat, clar))
    return s
