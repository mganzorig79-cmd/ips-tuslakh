"""/ask: одоогийн бодлогын хүү, инфляц, хадгаламжийн хүүг market.json-оос шууд хариулна (Gemini, RAG дуудахгүй)."""
import pytest
from fastapi.testclient import TestClient

import config
import demo
import ips
import rag
import server

client = TestClient(server.app)
MK = ips.market()


@pytest.fixture(params=[False, True], ids=["live", "demo"])
def calls(request, monkeypatch):
    """RAG руу явсан асуултуудыг бүртгэнэ. Сүлжээнд гарахгүй."""
    seen = []

    def fake(q, *a, **k):
        seen.append(q)
        return {"хариулт": "RAG", "олдсон": True, "эх_сурвалж": []}
    monkeypatch.setattr(config, "DEMO_MODE", request.param)
    monkeypatch.setattr(rag, "ask", fake)
    monkeypatch.setattr(demo, "ask", fake)
    monkeypatch.setattr(rag, "client", lambda *a, **k: pytest.fail("Gemini дуудсан"))
    return seen


def ask(q):
    r = client.post("/ask", json={"question": q})
    assert r.status_code == 200
    return r.json()


def test_policy_rate(calls):
    d = ask("Одоо бодлогын хүү хэдэн хувь вэ?")
    assert "12.5%" in d["хариулт"] and "2026-12-17" in d["хариулт"]
    assert "МОНЦАМЭ" in d["эх_сурвалж"][0] and MK["бодлогын_хүү"]["холбоос"] in d["эх_сурвалж"][0]
    assert d["олдсон"] is True and d["demo"] is False and not calls


@pytest.mark.parametrize("q,parts", [
    ("Бодлогын хүү хэд вэ?", ["12.5%"]),
    ("Одоогийн инфляц хэдэн хувьтай байна?", ["14%", "2026-11"]),
    ("Банкны хадгаламжийн хүү одоо хэд байна вэ?", ["11–12.5%", "2026-12-22"]),
    ("12 сарын хадгаламжийн хүү хэд вэ?", ["11–12.5%"]),
    ("Одоогийн инфляц, бодлогын хүү хэд вэ?", ["14%", "12.5%"]),
])
def test_current_values(calls, q, parts):
    d = ask(q)
    assert all(p in d["хариулт"] for p in parts), d["хариулт"]
    assert not calls


@pytest.mark.parametrize("q", [
    "2026 оны 6 сарын тайланд бодлогын хүү хэд вэ?",
    "2026 оны 6 сарын Мөнгөний бодлогын тайланд бодлогын хүү хэдэн хувь байна вэ?",
    "3-р сард инфляц хэд байсан бэ?",
    "Монголбанкны инфляцын зорилт хэдэн хувь вэ?",
    "Бодлогын хүү гэж юу вэ?",
    "Одоо инфляц яагаад өндөр байна вэ?",
    "Хадгаламжийн хүүгийн орлогод татвар ногддог уу? Хэдэн хувь вэ?",
    "Банкин дахь хадгаламжийн даатгалаар нэг хадгаламж эзэмшигчид хэдэн төгрөг хүртэл нөхөн төлбөр олгох вэ?",
    "6 сарын хадгаламжийн хүү хэд вэ?",
    "Долларын хадгаламжийн хүү хэд вэ?",
    "Ирэх жил инфляц хэд болох вэ?",
    "АНУ-ын инфляц хэд вэ?",
])
def test_other_questions_go_to_rag(calls, q):
    assert ask(q)["хариулт"] == "RAG" and calls == [q]


def test_same_answer_when_gemini_is_down(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)
    monkeypatch.setattr(rag, "ask", lambda *a, **k: (_ for _ in ()).throw(TimeoutError()))
    assert "12.5%" in ask("Одоо бодлогын хүү хэдэн хувь вэ?")["хариулт"]
