"""Gemini кирилл үгэнд өөр бичгийн үсэг хольсон бол тэр текстийг хэрэглэгчид харуулахгүй."""
import json
from types import SimpleNamespace

import pytest

import config
import extract
import ips

GOOD = {"зорилго": "Байр авах", "хугацаа_жил": 1, "хөрвөх_чадвар": "Өндөр", "чадвар": "Бага", "хүсэл": "Өндөр", "профайл": "Хамгаалалттай",
        "зөрчил": True, "зөрчлийн_тайлбар": "Хүсэл, боломж хоёр хооронд зөрчилтэй. ETF, 20% × 5 жил — «₮».", "тусгай_хязгаарлалт": None}
BROKEN = "хоёр хоო\u10e0онд зөрчилтэй"  # гүрж რ, ო: 2026-12-23-нд бодит сайт дээр гарсан


def ask(monkeypatch, answer, text="Би байр авна"):
    calls = []
    models = SimpleNamespace(generate_content=lambda **kw: calls.append(kw) or SimpleNamespace(text=json.dumps({**GOOD, **answer}, ensure_ascii=False)))
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test")
    monkeypatch.setattr(extract.genai, "Client", lambda **kw: SimpleNamespace(models=models))
    out = extract.analyze(text)["үр_дүн"]
    assert len(calls) == 1  # квот: дахин дуудахгүй
    return out


def test_normal_answer_is_untouched(monkeypatch):
    assert ask(monkeypatch, {}) == GOOD


@pytest.mark.parametrize("field,want", [("зөрчлийн_тайлбар", None), ("зорилго", "Таны бичсэн зорилго")])
def test_broken_text_is_dropped_but_the_judgement_stays(monkeypatch, field, want):
    out = ask(monkeypatch, {field: BROKEN})
    assert out == {**GOOD, field: want}


def test_a_ban_is_never_lost(monkeypatch):
    """Хориг нь зөвхөн харуулах текст биш: алга болбол хориглосон хэрэгсэл багцад орно."""
    out = ask(monkeypatch, {"тусгай_хязгаарлалт": "Тамхи, архинд оруулахгүй, " + BROKEN})
    plan = ips.build(ips.PlanRequest(үр_дүн=out, нэмэлт={}))
    assert "Хориг: Тамхи, архи" in json.dumps(plan["баримт"], ensure_ascii=False)


def test_letters_the_user_wrote_are_allowed(monkeypatch):
    assert ask(monkeypatch, {"зорилго": "თბილისი хотод сурах"}, "Би თბილისი хотод сурна")["зорилго"] == "თბილისი хотод сурах"
