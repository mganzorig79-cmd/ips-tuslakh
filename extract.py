"""Монгол текстээс IPS-ийн талбаруудыг Gemini ашиглан JSON болгон гаргана."""
import json
import re
import unicodedata
from typing import Literal, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel

import config

Түвшин = Literal["Бага", "Дунд", "Өндөр"]


class IPSҮр(BaseModel):
    зорилго: str
    хугацаа_жил: Optional[float]
    хөрвөх_чадвар: Түвшин
    чадвар: Түвшин
    хүсэл: Түвшин
    профайл: Literal["Хамгаалалттай", "Тэнцвэртэй", "Өсөлтийн"]
    зөрчил: bool
    зөрчлийн_тайлбар: Optional[str]
    тусгай_хязгаарлалт: Optional[str]


# ---------- Хувийн мэдээлэл арилгах ----------
from pii import clean_pii_count as redact  # noqa: E402  (хуучин нэрээр нь ч дуудаж болно)


# ---------- Prompt ----------
def _rules() -> str:
    return (config.BASE_DIR / "rules.txt").read_text(encoding="utf-8").strip()


PROMPT = """Та хөрөнгө оруулалтын бодлогын баримт бичиг (IPS) бэлтгэх туслах.
Хэрэглэгчийн бичсэн монгол текстээс доорх талбаруудыг гаргаж, зөвхөн JSON буцаана.

Талбарууд:
- зорилго: санхүүгийн гол зорилго, богино өгүүлбэрээр
- хугацаа_жил: зорилго хүртэлх хугацаа, жилээр (тодорхойгүй бол null)
- хөрвөх_чадвар: мөнгөө хэр хурдан бэлэн болгох хэрэгцээ — Бага/Дунд/Өндөр
- чадвар: эрсдэл даах чадвар (бодит нөхцөл) — Бага/Дунд/Өндөр
- хүсэл: эрсдэл даах хүсэл (сэтгэл зүй) — Бага/Дунд/Өндөр
- профайл: Хамгаалалттай/Тэнцвэртэй/Өсөлтийн
- зөрчил: чадвар ба хүсэл (эсвэл хугацаа ба хүсэл) хоорондоо зөрж байвал true
- зөрчлийн_тайлбар: зөрчил true бол энгийн монголоор тайлбар, үгүй бол null
- тусгай_хязгаарлалт: хэрэглэгчийн дурдсан хориг, хязгаарлалт (байхгүй бол null)

Шошголох дүрэм:
{rules}

Текстэд «[нуусан]» гэсэн хувийн мэдээллийн оронд тавьсан хэсэг байж болно — үүнийг үл тооно.

Хэрэглэгчийн текст:
\"\"\"{text}\"\"\"
"""


class ExtractError(Exception):
    pass


def _foreign_letters(answer: str | None, text: str) -> bool:
    """Кирилл, латин биш үсэг бий юу (Gemini заримдаа гүрж үсэг хольдог). Хэрэглэгч өөрөө бичсэн бол зөвшөөрнө."""
    return any(c.isalpha() and c not in text and not unicodedata.name(c, "").startswith(("CYRILLIC", "LATIN")) for c in answer or "")


def analyze(text: str, attempts: int | None = None) -> dict:
    """attempts=1 бол SDK алдаа гарахад дахин оролдохгүй (үнэлгээнд хэрэглэнэ)."""
    if not config.GEMINI_API_KEY:
        raise ExtractError("GEMINI_API_KEY тохируулаагүй байна (.env файлыг шалгана уу).")

    clean, removed = redact(text)
    http = types.HttpOptions(
        timeout=config.GEMINI_TIMEOUT_MS,  # хариу ирэхгүй бол үүрд хүлээхгүй
        retry_options=types.HttpRetryOptions(attempts=attempts) if attempts else None,
    )
    client = genai.Client(api_key=config.GEMINI_API_KEY, http_options=http)
    resp = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=PROMPT.format(rules=_rules(), text=clean),
        config=types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_schema=IPSҮр,
        ),
    )
    data = json.loads(resp.text)
    IPSҮр.model_validate(data)  # бүтэц зөв эсэхийг дахин шалгана
    # Эвдэрсэн тайлбарыг хасна: дүгнэлт хэвээр, хуудас бэлэн өгүүлбэрээ харуулна.
    # тусгай_хязгаарлалт-ыг хасахгүй: ips.py түүнээс хэрэглэгчийн хоригийг таньдаг
    for field, spare in (("зөрчлийн_тайлбар", None), ("зорилго", "Таны бичсэн зорилго")):
        if _foreign_letters(data.get(field), clean):
            data[field] = spare
    return {"үр_дүн": data, "нуусан_мэдээлэл": removed}
