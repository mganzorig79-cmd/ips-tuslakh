"""Вэб сервер: public/ хавтсыг үндсэн хуудас болгон үйлчилнэ."""
import logging
import time

import uvicorn
from fastapi import FastAPI, HTTPException
from typing import Literal

from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles

import config
import demo
import extract
import ips
import market_answers
import rag
import results
import risk
import timeouts

log = logging.getLogger("uvicorn.error")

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


async def with_deadline(fn, seconds: float, *args):
    """Дотоод тооцоо (сүлжээгүй). Хугацаа хэтэрвэл 504."""
    try:
        return await timeouts.run(fn, seconds, *args)
    except timeouts.DeadlineExceeded:
        raise HTTPException(504, "Сервер хугацаандаа амжсангүй. Түр хүлээгээд дахин оролдоно уу.")


def is_permanent(e: Exception) -> bool:
    """4xx (буруу түлхүүр, буруу хүсэлт): дахин оролдоод нэмэргүй, жишээ хариугаар халхлахгүй."""
    code = getattr(e, "code", None)
    return isinstance(code, int) and 400 <= code < 500


async def gemini_or_fallback(live, fallback, seconds: float, known_error, what: str):
    """Gemini-г хугацаатай дуудна.

    Квот, ачаалал (503), хугацаа хэтрэх → шууд нөөц хариу. Танигдаагүй алдаа (эвдэрсэн JSON, холболт тасрах г.м.)
    → нийт хугацаандаа багтааж нэг удаа дахин оролдоно, болохгүй бол нөөц хариу.
    """
    deadline = time.monotonic() + seconds
    for attempt in (1, 2):
        try:
            return await timeouts.run(live, max(deadline - time.monotonic(), 0.1)) | {"demo": False}
        except Exception as e:
            reason = demo.fallback_reason(e)  # 429 / 500 / 503 / timeout
            if reason:
                break
            if isinstance(e, known_error):
                raise HTTPException(503, str(e))
            # Зөвхөн алдааны төрөл: мессежид нь хэрэглэгчийн текст орсон байж болзошгүй тул лог руу бичихгүй
            log.warning("Gemini алдаа: %s (оролдлого %d)", type(e).__name__, attempt)
            if is_permanent(e):
                raise HTTPException(502, f"{what}: {type(e).__name__}. Түр хүлээгээд дахин оролдоно уу.")
            reason = "Gemini-ийн хариу алдаатай ирлээ"
    return await with_deadline(fallback, config.LOCAL_TIMEOUT_S, reason)


@app.post("/analyze")
async def analyze(req: AnalyzeRequest):
    text = check_text(req.text, "Зорилго, нөхцөлийн текст")
    if config.DEMO_MODE:
        return await with_deadline(demo.analyze, config.LOCAL_TIMEOUT_S, text, "DEMO_MODE=true")
    return await gemini_or_fallback(
        lambda: extract.analyze(text), lambda why: demo.analyze(text, why),
        config.ANALYZE_TIMEOUT_S, extract.ExtractError, "Gemini-ээс хариу авахад алдаа гарлаа")


@app.post("/ips-plan")
async def ips_plan(req: ips.PlanRequest):
    """Дэлгэрэнгүй IPS + үнэт цаасны төрөл. Gemini дуудахгүй: ил тод дүрмээр тооцно."""
    return await with_deadline(ips.build, config.LOCAL_TIMEOUT_S, req)


@app.get("/api/examples")
def api_examples():
    """Нүүр хуудасны «Жишээгээр бөглөх» товчинд зориулсан 3 жишээ."""
    return [{k: ex[k] for k in ("id", "нэр", "текст", "тоо")} for ex in demo.examples()]


class RiskRequest(BaseModel):
    нас: int = Field(ge=18, le=100)
    сарын_орлого: float | None = Field(default=None, ge=0, description="₮, сард; байхгүй бол 0")
    нийт_өр: float = Field(ge=0)
    нөөц_мөнгө: float = Field(ge=0)
    цэвэр_хөрөнгө: float  # хадгаламж + байр, бусад хөрөнгө − өр; сөрөг байж болно
    бусад_хөрөнгө: float | None = Field(default=None, ge=0, description="байр, бусад хөрөнгийн үнэ, ₮")
    байртай: bool
    хүүхдийн_тоо: int = Field(ge=0, le=20)
    гэрлэсэн: bool
    боловсрол: Literal[
        "Бүрэн дунд бус", "Бүрэн дунд", "Дээд боловсролгүй коллеж", "Бакалавр ба түүнээс дээш"
    ]


@app.post("/risk-score")
async def risk_score(req: RiskRequest):
    try:
        return await with_deadline(risk.score, config.LOCAL_TIMEOUT_S, req.model_dump())
    except risk.RiskError as e:
        raise HTTPException(503, str(e))


class AskRequest(BaseModel):
    question: str = ""


@app.post("/ask")
async def ask(req: AskRequest):
    q = check_text(req.question, "Асуулт")
    if direct := market_answers.answer(q):  # одоогийн хүү, инфляц: хуудасны тоотой ижил, Gemini-гүй
        return direct
    if config.DEMO_MODE:
        return await with_deadline(demo.ask, config.ASK_TIMEOUT_S, q, "DEMO_MODE=true")
    # Gemini гацсан бол нөөц хариунд дахин embedding дуудахгүй (offline) — эс бөгөөс дахин хүлээнэ
    return await gemini_or_fallback(
        lambda: rag.ask(q), lambda why: demo.ask(q, why, offline="timeout" in why),
        config.ASK_TIMEOUT_S, rag.RagError, "Хариулт гаргахад алдаа гарлаа")


@app.get("/results")
def get_results():
    """Загварын үр дүнгийн хуудсанд: ML, LLM vs keyword, RAG үнэлгээ. Файлгүй хэсэг нь null."""
    return results.all_results()


# public/ хавтсыг "/" хаяг дээр үйлчилнэ (index.html автоматаар нээгдэнэ).
class FreshStaticFiles(StaticFiles):
    """Хөтөч файл бүрийг шинэ эсэхийг асууж байж ашиглана (өөрчлөгдөөгүй бол 304). Deploy-ийн дараа хуучин дизайн үлдэхгүй."""
    def file_response(self, *args, **kwargs):
        res = super().file_response(*args, **kwargs)
        res.headers["Cache-Control"] = "no-cache"
        return res


app.mount("/", FreshStaticFiles(directory=config.PUBLIC_DIR, html=True), name="public")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=config.PORT, timeout_keep_alive=10, timeout_graceful_shutdown=10)
