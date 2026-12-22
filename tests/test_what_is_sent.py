"""Gemini рүү яг юу явдгийг батална: зөвхөн дугаар нь нуугдсан текст. Маягтын тоон талбарууд явахгүй."""
import json

import pytest
from fastapi.testclient import TestClient

import config
import demo
import extract
import rag
import server

client = TestClient(server.app)
PII = "Утас 99112233, данс 5012345678, имэйл bat@gmail.com, регистр УБ90010112."
SECRETS = ["99112233", "5012345678", "bat@gmail.com", "90010112"]


@pytest.fixture
def sent(monkeypatch):
    """genai.Client-ийг орлож, илгээх гэсэн бүх агуулгыг цуглуулна. Сүлжээнд гарахгүй."""
    out = []

    class Models:
        def generate_content(self, **kw):
            out.append(str(kw["contents"]))
            ok = demo.examples()[0]["үр_дүн"]
            return type("R", (), {"text": json.dumps(ok | {"хариулт": "тест", "ашигласан": [1]})})()

        def embed_content(self, **kw):
            out.append(str(kw["contents"]))
            vec = rag.collection().get(limit=1, include=["embeddings"])["embeddings"][0]
            return type("R", (), {"embeddings": [type("E", (), {"values": list(map(float, vec))})()]})()

    fake = type("C", (), {"__init__": lambda self, **kw: None, "models": Models()})
    monkeypatch.setattr(config, "DEMO_MODE", False)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test")
    monkeypatch.setattr(extract.genai, "Client", fake)
    monkeypatch.setattr(rag.genai, "Client", fake)
    return out


def test_analyze_sends_only_masked_text(sent):
    assert client.post("/analyze", json={"text": "5 жилийн дараа байр авна. " + PII}).json()["demo"] is False
    assert len(sent) == 1 and "5 жилийн дараа байр авна" in sent[0]
    assert not [s for s in SECRETS if s in sent[0]]


def test_ask_masks_both_embedding_and_answer_requests(sent):
    assert client.post("/ask", json={"question": "Хадгаламжийн даатгал гэж юу вэ? " + PII}).json()["demo"] is False
    assert len(sent) == 2 and not [s for s in SECRETS if s in "".join(sent)]


def test_form_numbers_are_never_sent(sent):
    ex = demo.examples()[0]
    t = ex["тоо"]
    plan = {"үр_дүн": ex["үр_дүн"], "нэмэлт": {k: v for k, v in t.items() if k in server.ips.Details.model_fields}}
    risk = {k: t[k] for k in ("нас", "сарын_орлого", "нийт_өр", "байртай", "хүүхдийн_тоо", "гэрлэсэн", "боловсрол")}
    risk |= {"нөөц_мөнгө": t["хадгаламж"], "цэвэр_хөрөнгө": 0, "бусад_хөрөнгө": t["бусад_хөрөнгө"]}
    assert client.post("/ips-plan", json=plan).status_code == 200
    assert client.post("/risk-score", json=risk).status_code == 200
    assert sent == []


def test_page_says_what_is_sent():
    page = (config.PUBLIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "Таны бичсэн текстийг хувийн дугааруудыг нууж байгаад Google Gemini рүү илгээнэ." in page
    # Зорилтот дүн, хугацаа одоо өгүүлбэрт ордог тул Gemini рүү явна: үүнийг нуухгүй хэлнэ
    assert "Өгүүлбэрт орсон зорилтот дүн, хугацаа хамт явна. Бусад тоон талбарыг илгээхгүй." in page


@pytest.mark.parametrize("amount", ["100 сая ₮", "12.5 сая ₮", "99,112,233 ₮", "1.5 тэрбум ₮", "123,456,789 ₮"])
def test_generated_sentence_is_not_masked(sent, amount):
    text = f"10 жилийн дараа байр авахаар {amount} хуримтлуулмаар байна."
    client.post("/analyze", json={"text": text})
    assert text in sent[0]


def test_demo_people_have_home_price():
    price = {e["id"]: e["тоо"].get("бусад_хөрөнгө") for e in demo.examples()}
    assert price == {"tentsvertei": 120_000_000, "osoltiin": 180_000_000, "zorchiltei": None}
