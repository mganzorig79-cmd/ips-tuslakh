"""Вэб сервер: public/ хавтсыг үндсэн хуудас болгон үйлчилнэ."""
import uvicorn
from fastapi import FastAPI, HTTPException
from typing import Literal

from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles

import config
import demo
import extract
import llm
import rag
import results
import risk

app = FastAPI(title="IPS Туслах")


@app.get("/api/health")
def health():
    # Түлхүүрийн утгыг биш, зөвхөн тохируулсан эсэхийг харуулна.
    return {"status": "ok", "gemini_key_set": bool(config.GEMINI_API_KEY), "demo_mode": config.DEMO_MODE}


class AnalyzeRequest(BaseModel):
    text: str = ""


def check_text(text: str, what: str) -> str:
    """Хоосон эсвэл хэт урт текстэд ойлгомжтой монгол алдаа буцаана."""
    if not text or not text.strip():
        raise HTTPException(400, f"{what} хоосон байна. Хэдэн өгүүлбэрээр бичнэ үү.")
    if len(text) > config.MAX_TEXT_CHARS:
        raise HTTPException(
            413, f"{what} хэт урт байна ({len(text)} тэмдэгт). "
                 f"{config.MAX_TEXT_CHARS} тэмдэгтээс хэтрэхгүй бичнэ үү.")
    return text.strip()


@app.post("/analyze")
def analyze(req: AnalyzeRequest):
    text = check_text(req.text, "Зорилго, нөхцөлийн текст")
    if config.DEMO_MODE:
        return demo.analyze(text, "DEMO_MODE=true")
    try:
        return extract.analyze(text) | {"demo": False}
    except Exception as e:
        if demo.is_quota_error(e):  # Gemini-ийн хязгаар → жишээ хариу руу автоматаар шилжинэ
            return demo.analyze(text, "Gemini-ийн хязгаар (429)")
        if llm.is_busy_error(e):
            return demo.analyze(text, "Gemini завгүй байна (503/504)")
        if isinstance(e, extract.ExtractError):
            raise HTTPException(503, str(e))
        raise HTTPException(502, f"Gemini-ээс хариу авахад алдаа гарлаа: {e}")


@app.get("/api/examples")
def api_examples():
    """Нүүр хуудасны «Жишээгээр бөглөх» товчинд зориулсан 3 жишээ."""
    return [{k: ex[k] for k in ("id", "нэр", "текст", "тоо")} for ex in demo.examples()]


class RiskRequest(BaseModel):
    нас: int = Field(ge=18, le=100)
    сарын_орлого: float | None = Field(default=None, ge=0, description="₮, сард; байхгүй бол 0")
    нийт_өр: float = Field(ge=0)
    нөөц_мөнгө: float = Field(ge=0)
    цэвэр_хөрөнгө: float  # сөрөг байж болно
    байртай: bool
    хүүхдийн_тоо: int = Field(ge=0, le=20)
    гэрлэсэн: bool
    боловсрол: Literal[
        "Бүрэн дунд бус", "Бүрэн дунд", "Дээд боловсролгүй коллеж", "Бакалавр ба түүнээс дээш"
    ]


@app.post("/risk-score")
def risk_score(req: RiskRequest):
    try:
        return risk.score(req.model_dump())
    except risk.RiskError as e:
        raise HTTPException(503, str(e))


class AskRequest(BaseModel):
    question: str = ""


@app.post("/ask")
def ask(req: AskRequest):
    q = check_text(req.question, "Асуулт")
    if config.DEMO_MODE:
        return demo.ask(q, "DEMO_MODE=true")
    try:
        return rag.ask(q) | {"demo": False}
    except Exception as e:
        if demo.is_quota_error(e):
            return demo.ask(q, "Gemini-ийн хязгаар (429)")
        if llm.is_busy_error(e):
            return demo.ask(q, "Gemini завгүй байна (503/504)")
        if isinstance(e, rag.RagError):
            raise HTTPException(503, str(e))
        raise HTTPException(502, f"Хариулт гаргахад алдаа гарлаа: {e}")


@app.get("/results")
def get_results():
    """Загварын үр дүнгийн хуудсанд: ML, LLM vs keyword, RAG үнэлгээ. Файлгүй хэсэг нь null."""
    return results.all_results()


# public/ хавтсыг "/" хаяг дээр үйлчилнэ (index.html автоматаар нээгдэнэ).
app.mount("/", StaticFiles(directory=config.PUBLIC_DIR, html=True), name="public")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=config.PORT)
