"""Сравнение классификатора и LLM на всех остановках S01–S10.

uv run python scripts/eval_ai.py
"""
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "backend"))
load_dotenv(ROOT / ".env")

from app.ai.classifier import TextClassifier  # noqa: E402
from app.ai.llm import LlmExplainer, hint  # noqa: E402
from app.ai.resolver import resolve  # noqa: E402
from app.domain.stops import match_stops  # noqa: E402
from app.ingest.csv_loader import import_folder  # noqa: E402
from app.store.db import make_session_factory  # noqa: E402
from app.store.projection import list_shifts, load_shift  # noqa: E402


def main() -> None:
    session = make_session_factory("sqlite://")()
    for f in ("basic/S01", "advanced"):
        import_folder(session, ROOT / "data" / "teams" / f)

    clf, llm = TextClassifier(), LlmExplainer()
    if not llm.enabled:
        sys.exit("NVIDIA_API_KEY не задан в .env")
    print(f"модель: {llm.model}\n")

    agree = clarify_match = n = 0
    for m, s in list_shifts(session):
        for st in match_stops(load_shift(session, m, s)):
            base = resolve(clf, st.machine_text, st.master_text)
            t = time.monotonic()
            ans = llm.ask(st.machine_text, st.master_text, hint(base))
            dt = time.monotonic() - t
            n += 1
            if ans is None:
                print(f"{st.record_id:8} LLM: нет ответа ({dt:.1f} с)")
                continue
            agree += ans.category == base.category
            clarify_match += ans.needs_clarification == base.needs_clarification
            mark = "✓" if ans.category == base.category else "≠"
            print(f"{st.record_id:8} {mark} клф={base.category:15} llm={ans.category:15} "
                  f"уточн={int(base.needs_clarification)}/{int(ans.needs_clarification)} {dt:4.1f} с")
            print(f"         {ans.explanation}")
            if ans.question:
                print(f"         ? {ans.question}")
    print(f"\nкатегория совпала: {agree}/{n} · флаг «уточните» совпал: {clarify_match}/{n}")


if __name__ == "__main__":
    main()
