from datetime import datetime, timezone

import pytest

from app.ai.classifier import TextClassifier
from app.ai.llm import LlmExplainer, parse
from app.ai.resolver import resolve
from app.ai.service import CauseAdvisor
from app.domain.models import Message, Note, StateInterval
from app.domain.stops import MatchedNote, Stop


@pytest.fixture(scope="module")
def clf():
    return TextClassifier()


@pytest.mark.parametrize(
    "machine, master, category, clarify, reason",
    [
        ("Зафиксировано падение давления в контуре", "Устранили течь, после проверки запустились.", "поломка", False, "agree"),
        ("Нижний уровень в бункере", "Гранулу подвезли только к концу остановки.", "ожидание сырья", False, "agree"),
        ("Выбран режим настройки", "Поставили другую форму, проверили первый отлив.", "переналадка", False, "agree"),
        ("Цикл остановлен с панели", "Пересчитывали тару по просьбе ОТК.", "иное", False, "note_refines"),
        ("Автоматический цикл прерван", "Вернулись к работе. Подробностей в журнале нет.", "иное", True, "no_info"),
        ("Сработала защита гидронасоса", "В сменном журнале указано ожидание материала. Связь с аварией не подтверждена.", "ожидание сырья", True, "conflict"),
    ],
)
def test_resolve_cases(clf, machine, master, category, clarify, reason):
    s = resolve(clf, machine, master)
    assert (s.category, s.needs_clarification, s.reason) == (category, clarify, reason)


@pytest.mark.parametrize(
    "text, label",
    [  # фраз нет в обучающем наборе
        ("Течь масла из гидроцилиндра", "поломка"),
        ("Ждём гранулу со склада", "ожидание сырья"),
        ("Меняли форму на другое изделие", "переналадка"),
    ],
)
def test_generalizes_to_new_phrases(clf, text, label):
    assert clf.predict(text).label == label


def _dataset_phrases() -> set[str]:
    import csv
    from pathlib import Path

    root = Path(__file__).parents[2] / "data" / "teams"
    out = set()
    for f, col in [(p, "message") for p in root.rglob("messages.csv")] + [(p, "comment") for p in root.rglob("notes.csv")]:
        with f.open(encoding="utf-8-sig") as fh:
            out |= {" ".join(r[col].lower().split()) for r in csv.DictReader(fh)}
    return out


def test_seed_has_no_dataset_phrases():
    """Данные кейса — только для проверки; в обучающем наборе их быть не должно."""
    from app.ai.seed import SEED

    phrases = _dataset_phrases()
    assert phrases, "данные кейса не найдены"
    leaked = [t for t, _ in SEED if " ".join(t.lower().split()) in phrases]
    assert leaked == []


def test_learn_from_master(clf):
    c = TextClassifier()
    c.learn("Пожарная тревога, эвакуация", "иное")
    assert c.predict("Пожарная тревога, эвакуация").label == "иное"


def test_parse_llm_json():
    a = parse('Ответ: {"category": "поломка", "confidence": 0.9, "needs_clarification": false, "explanation": "Течь.", "question": ""}', "m")
    assert a.category == "поломка" and a.confidence == 0.9
    assert parse('{"category": "космос"}', "m") is None
    assert parse("нет json", "m") is None


def _stop(machine: str, master: str) -> Stop:
    t = datetime(2026, 11, 1, 4, 40, tzinfo=timezone.utc)
    return Stop(
        StateInterval("X", t, t, "STOP"),
        [Message("A", t, machine)],
        [MatchedNote(Note("N", t, t, master), 60)],
    )


def test_advisor_offline_uses_template():
    adv = CauseAdvisor(llm=LlmExplainer(api_key=""))
    s, q = adv.suggest(_stop("Сработала защита гидронасоса", "Связь с аварией не подтверждена, ждали материал"))
    assert s.source == "classifier" and s.needs_clarification and q
    assert "разные причины" in s.explanation


class FakeLlm(LlmExplainer):
    """LLM-заглушка: отвечает без сети."""

    def __init__(self):
        super().__init__(api_key="")
        self.calls = 0

    @property
    def enabled(self) -> bool:
        return True

    def _ask(self, machine_text, master_text, context=""):
        self.calls += 1
        return parse('{"category": "поломка", "confidence": 0.9, "needs_clarification": false, '
                     '"explanation": "LLM: течь гидравлики.", "question": ""}', "fake")


def test_llm_runs_in_background_and_notifies():
    import threading
    done = threading.Event()
    notified = []
    adv = CauseAdvisor(llm=FakeLlm(), on_ready=lambda k: (notified.append(k), done.set()))
    stop = _stop("Зафиксировано падение давления в контуре", "Устранили течь")

    s1, _ = adv.suggest(stop, notify_key=("TPA-01", "S01"))
    assert s1.source == "classifier"  # экран не ждёт LLM
    assert done.wait(5) and notified == [("TPA-01", "S01")]

    s2, _ = adv.suggest(stop)
    assert s2.source == "llm:fake" and s2.explanation.startswith("LLM") and not s2.llm_pending
    assert adv.llm.calls == 1  # из кэша


def test_learn_is_instant_and_refits_later():
    import time
    c = TextClassifier(refit_delay_s=0.2)
    c.learn("Пожарная тревога, эвакуация", "иное")
    assert c.predict("пожарная  тревога, эвакуация").confidence == 1.0  # память по формулировке
    time.sleep(1.5)  # отложенное переобучение
    assert c.predict("Пожарная тревога, эвакуация цеха").label == "иное"


def test_holdout_is_unseen():
    from app.ai.evaluation import load_holdout
    from app.ai.seed import SEED

    seed = {" ".join(t.lower().split()) for t, _ in SEED}
    cases = load_holdout()
    assert len(cases) >= 30
    assert [c for c in cases if {" ".join(c.machine.lower().split()), " ".join(c.master.lower().split())} & seed] == []


def test_classifier_on_holdout(clf):
    """Нижняя планка на фразах, которых модель не видела (замер: 29/30 и 27/30)."""
    from app.ai.evaluation import evaluate, load_holdout

    sc = evaluate(lambda m, n: (lambda s: (s.category, s.needs_clarification))(resolve(clf, m, n)), load_holdout())
    assert sc.category_acc >= 0.9
    assert sc.clarify_acc >= 0.85


def test_llm_disagreement_asks_master():
    """LLM (заглушка: «поломка») не согласна с классификатором -> категория классификатора + «уточните»."""
    adv = CauseAdvisor(llm=FakeLlm())
    s, q = adv.suggest(_stop("Низкий уровень материала", "Ждали гранулу со склада"), wait=True)
    assert s.category == "ожидание сырья" and s.needs_clarification and q
    assert "расходятся" in s.explanation


def test_unexpected_label_waits_for_confirmation():
    """Одно случайное нажатие вопреки обоим сигналам модель не портит; повтор — принимается."""
    adv = CauseAdvisor(clf=TextClassifier(refit_delay_s=3600), llm=LlmExplainer(api_key=""))
    stop = _stop("Падение давления в контуре", "Устранили течь масла")
    assert not adv.learn(stop, "иное")
    assert adv.clf.predict("Устранили течь масла").label == "поломка"
    assert adv.learn(stop, "иное")  # второе такое же решение
    assert adv.clf.predict("Устранили течь масла").label == "иное"


def test_correction_replaces_previous_example():
    c = TextClassifier(refit_delay_s=3600)
    c.learn("Пожарная тревога, эвакуация", "поломка")
    c.learn("Пожарная тревога, эвакуация", "иное")
    assert c.predict("Пожарная тревога, эвакуация").label == "иное"
    assert sum(t == "Пожарная тревога, эвакуация" for t, _ in c._examples) == 1


def test_no_cause_phrase_is_not_learned():
    adv = CauseAdvisor(clf=TextClassifier(refit_delay_s=3600), llm=LlmExplainer(api_key=""))
    stop = _stop("Цикл прерван", "Причина не указана")
    assert not adv.learn(stop, "поломка") and not adv.learn(stop, "поломка")
    assert adv.clf.predict("Причина не указана").label == "неясно"
