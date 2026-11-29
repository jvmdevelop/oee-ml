"""Оценка ИИ на отложенном наборе (эталон, вручную) + согласие на остановках S01–S10.

uv run python scripts/eval_ai.py          # классификатор; LLM — если задан NVIDIA_API_KEY
LLM получает только записи станка и мастера — без ответа классификатора (независимое мнение).
"""
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "backend"))
load_dotenv(ROOT / ".env")

from app.ai.classifier import TextClassifier  # noqa: E402
from app.ai.evaluation import Score, evaluate, load_holdout  # noqa: E402
from app.ai.llm import LlmExplainer  # noqa: E402
from app.ai.resolver import resolve  # noqa: E402
from app.domain.stops import match_stops  # noqa: E402
from app.ingest.csv_loader import import_folder  # noqa: E402
from app.store.db import make_session_factory  # noqa: E402
from app.store.projection import list_shifts, load_shift  # noqa: E402


def report(name: str, sc: Score) -> None:
    print(f"\n{name}: категория {sc.category}/{sc.n} ({sc.category_acc:.0%}) · "
          f"«уточните» {sc.clarify}/{sc.n} ({sc.clarify_acc:.0%})")
    for k in sorted(sc.per_class_n):
        print(f"  {k:15} {sc.per_class[k]}/{sc.per_class_n[k]}")
    for c, cat, clar in sc.errors:
        print(f"  ✗ {c.machine or '—'} | {c.master or '—'} → {cat}, уточн={int(clar)}; "
              f"эталон {c.category}, уточн={int(c.clarify)}")


def main() -> None:
    cases = load_holdout()
    clf, llm = TextClassifier(), LlmExplainer()

    def by_clf(m: str, n: str):
        s = resolve(clf, m, n)
        return s.category, s.needs_clarification

    def by_llm(m: str, n: str):
        a = llm.ask(m, n)
        return (a.category, a.needs_clarification) if a else None

    print(f"Отложенный набор: {len(cases)} остановок, размечены вручную, нет в обучении.")
    report("Классификатор", evaluate(by_clf, cases))
    if not llm.enabled:
        print("\nLLM: NVIDIA_API_KEY не задан — пропуск.")
        return
    report(f"LLM ({llm.model})", evaluate(by_llm, cases))

    # остановки кейса: эталона нет (ответы жюри не используем) -> только согласие двух мнений
    session = make_session_factory("sqlite://")()
    for f in ("basic/S01", "advanced"):
        import_folder(session, ROOT / "data" / "teams" / f)
    same = n = missed = 0
    for m, s in list_shifts(session):
        for st in match_stops(load_shift(session, m, s)):
            a, b = by_clf(st.machine_text, st.master_text), by_llm(st.machine_text, st.master_text)
            if b is None:
                missed += 1
                continue
            n += 1
            same += a[0] == b[0]
    print(f"\nS01–S10: классификатор и LLM независимо совпали в {same}/{n} (согласие, не точность)"
          + (f"; LLM не ответила: {missed}" if missed else "") + ".")


if __name__ == "__main__":
    main()
