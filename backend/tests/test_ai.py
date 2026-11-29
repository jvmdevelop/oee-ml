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

    def _ask(self, machine_text, master_text, hint, context=""):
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
