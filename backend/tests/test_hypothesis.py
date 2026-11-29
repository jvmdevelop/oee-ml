"""Гипотеза первопричины при противоречии станка и мастера."""
from app.ai.hypothesis import build

MACHINE = "Сработала защита гидронасоса"
MASTER = "В сменном журнале указано ожидание материала. Связь с аварией не подтверждена."


def test_master_denies_alarm_link():
    h = build("поломка", "ожидание сырья", MACHINE, MASTER, coverage=0.95)
    assert (h.category, h.alternative) == ("ожидание сырья", "поломка")
    assert any("Связь с аварией не подтверждена" in e.text for e in h.evidence)
    assert any("95 %" in e.text for e in h.evidence)


def test_short_note_and_past_decisions_point_to_machine():
    past = [(MACHINE, "поломка"), (MACHINE, "поломка"), ("Другое сообщение", "ожидание сырья")]
    h = build("поломка", "ожидание сырья", MACHINE, "Ждали материал", coverage=0.2, past=past)
    assert h.category == "поломка"
    assert any("2 раз" in e.text and e.supports == "поломка" for e in h.evidence)


def test_tie_goes_to_master():
    h = build("поломка", "ожидание сырья", MACHINE, "Ждали материал", coverage=0.2)
    assert h.category == "ожидание сырья"  # 1:1 -> заметка уточняет причину
