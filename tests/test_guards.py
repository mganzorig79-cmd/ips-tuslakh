"""ML guard, оролтын хязгаар, текстийг хадгалахгүй байгаа эсэх."""
import os

import pytest
from fastapi.testclient import TestClient

import config
import rag
import server

client = TestClient(server.app)
BASE = {"нас": 30, "сарын_орлого": 2_000_000, "нийт_өр": 0, "нөөц_мөнгө": 2_000_000,
        "цэвэр_хөрөнгө": 10_000_000, "байртай": False, "хүүхдийн_тоо": 0, "гэрлэсэн": False,
        "боловсрол": "Бүрэн дунд"}  # жилийн орлого 24 сая


# ---------- 1. ML guard ----------
def test_normal_person_in_range():
    r = client.post("/risk-score", json=BASE).json()
    assert r["out_of_range"] is False and "тайлбар" not in r
    assert r["ангилал"] in ("Бага", "Дунд", "Өндөр")


@pytest.mark.parametrize("change", [
    {"сарын_орлого": 0},                    # орлого 0
    {"сарын_орлого": None},                 # орлого оруулаагүй
    {"нийт_өр": 500_000_000},               # debt_to_income → 20
    {"нөөц_мөнгө": 250_000_000},            # liq_months → 120
    {"цэвэр_хөрөнгө": -300_000_000},        # nw_to_income → -10
    {"цэвэр_хөрөнгө": 2_500_000_000},       # nw_to_income → 100
])
def test_out_of_range_flagged(change):
    body = {**BASE, **change}
    if change.get("сарын_орлого", 1) is None:
        body.pop("сарын_орлого")
    r = client.post("/risk-score", json=body)
    assert r.status_code == 200
    d = r.json()
    assert d["out_of_range"] is True
    assert d["тайлбар"] == "Оруулсан тоо загварын сурсан хүрээнээс гадуур тул ML оноо найдвартай биш"
    assert d["шалтгаан"] and "ангилал" in d  # оноо саарал харагдахын тулд буцаана


@pytest.mark.parametrize("extra", [{}, {"бусад_хөрөнгө": None}, {"бусад_хөрөнгө": 0}])
def test_home_without_price_is_unreliable(extra):
    d = client.post("/risk-score", json={**BASE, "байртай": True, **extra}).json()
    assert d["out_of_range"] is True and "байрны үнээ оруулаагүй" in d["тайлбар"]


def test_home_with_price_is_reliable():
    body = {**BASE, "байртай": True, "бусад_хөрөнгө": 150_000_000, "цэвэр_хөрөнгө": 152_000_000}
    d = client.post("/risk-score", json=body).json()
    assert d["out_of_range"] is False and d["шинжүүд"]["nw_to_income"] == pytest.approx(152 / 24, abs=0.001)


def test_no_home_needs_no_price():
    assert client.post("/risk-score", json=BASE).json()["out_of_range"] is False


# ---------- 4. Оролтын хязгаар ----------
@pytest.mark.parametrize("url,field", [("/analyze", "text"), ("/ask", "question")])
@pytest.mark.parametrize("value", ["", "   \n\t "])
def test_empty_text_clear_message(url, field, value):
    r = client.post(url, json={field: value})
    assert r.status_code == 400
    assert "хоосон" in r.json()["detail"]


@pytest.mark.parametrize("url,field", [("/analyze", "text"), ("/ask", "question")])
def test_too_long_text_rejected(url, field):
    r = client.post(url, json={field: "а" * (config.MAX_TEXT_CHARS + 1)})
    assert r.status_code == 413
    assert "2000" in r.json()["detail"]


def test_exactly_max_length_allowed(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    r = client.post("/analyze", json={"text": "б" * config.MAX_TEXT_CHARS})
    assert r.status_code == 200


# ---------- 3. Хэрэглэгчийн текстийг хадгалахгүй ----------
SECRET = "НУУЦТЕСТ7731 тэтгэвэр 25 жил хувьцаа"


def _snapshot():
    out = {}
    for dirpath, dirs, files in os.walk(config.BASE_DIR):
        dirs[:] = [d for d in dirs if d not in (".venv", "__pycache__", ".pytest_cache", "chroma")]
        for f in files:
            p = os.path.join(dirpath, f)
            out[p] = os.stat(p).st_mtime_ns
    return out


def test_user_text_not_stored(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(rag, "embed", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no net")))
    chroma_before = rag.collection().count()
    before = _snapshot()

    assert client.post("/analyze", json={"text": SECRET}).status_code == 200
    assert client.post("/ask", json={"question": SECRET}).status_code == 200

    after = _snapshot()
    assert after == before, f"Файл үүссэн/өөрчлөгдсөн: {set(after.items()) ^ set(before.items())}"
    assert rag.collection().count() == chroma_before, "Chroma-д юм нэмэгдсэн"
    for p in after:  # төслийн аль ч файлд нууц текст байх ёсгүй
        if p.endswith((".json", ".csv", ".log", ".txt")):
            assert "НУУЦТЕСТ7731" not in open(p, encoding="utf-8", errors="ignore").read(), p
