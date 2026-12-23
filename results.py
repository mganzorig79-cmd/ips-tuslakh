"""/results: үнэлгээний файлуудаас тоог уншина. Файл байхгүй бол None — тоо зохиохгүй."""
import csv
import json
import math
import sys

import config

sys.path.insert(0, str(config.BASE_DIR / "eval"))
from run_eval import TEST_FROM, metrics  # noqa: E402  (run_eval-тэй яг ижил аргаар тооцно)

EVAL = config.BASE_DIR / "eval"


def _when(path) -> str | None:
    """Үнэлгээ хийсэн огноо. Файлын цагийг ашиглахгүй: Render дээр тэр нь сайт шинэчилсэн цаг болдог."""
    dates = EVAL / "dates.json"
    return json.loads(dates.read_text(encoding="utf-8")).get(path.name) if dates.exists() else None


def _bool(v):
    return {"True": True, "False": False}.get(str(v).strip(), None)


def _clean(m):
    if not m:
        return None
    return {k: (None if isinstance(v, float) and math.isnan(v) else round(v, 3) if isinstance(v, float) else v)
            for k, v in m.items()}


PROFILES = ["Хамгаалалттай", "Тэнцвэртэй", "Өсөлтийн"]  # болгоомжтойгоос эрсдэлтэй рүү


def confusion(rows: list[dict], pred: str) -> dict | None:
    """3x3 хүснэгт: мөр = зөв профайл, багана = таасан. Үнэлэгдээгүй мөрийг алгасна."""
    if pred == "llm":
        rows = [r for r in rows if r.get("llm_төлөв") in ("үнэлэгдсэн", "кэш")]
    if not rows:
        return None
    m = [[0] * 3 for _ in PROFILES]
    for r in rows:
        m[PROFILES.index(r["зөв_профайл"])][PROFILES.index(r[f"{pred}_профайл"])] += 1
    risky = sum(m[i][j] for i in range(3) for j in range(3) if j > i)
    return {"тоо": m, "n": len(rows), "эрсдэлтэй_тал": risky, "эрсдэлтэй_хувь": round(risky / len(rows) * 100, 1),
            "болгоомжтой_тал": sum(m[i][j] for i in range(3) for j in range(3) if j < i)}


def ml() -> dict | None:
    p = config.DATA_DIR / "ml_results.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def llm_eval() -> dict | None:
    """run_eval.py-ийн хамгийн сүүлийн үр дүн (eval/results.csv)."""
    path = EVAL / "results.csv"
    if not path.exists():
        return None
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return None
    has_llm = "llm_төлөв" in rows[0]
    for r in rows:
        r["зөв_зөрчил"] = bool(_bool(r["зөв_зөрчил"]))
        r["baseline_зөрчил"] = bool(_bool(r["baseline_зөрчил"]))
        if has_llm:
            r["llm_зөрчил"] = bool(_bool(r["llm_зөрчил"]))
    done = sum(r["llm_төлөв"] in ("үнэлэгдсэн", "кэш") for r in rows) if has_llm else 0

    def section(name, rr):
        return {"нэр": name, "baseline": _clean(metrics(rr, "baseline")),
                "llm": _clean(metrics(rr, "llm")) if has_llm else None}

    return {
        "файл": "eval/results.csv", "огноо": _when(path), "нийт": len(rows),
        "llm_ажилласан": has_llm,
        "llm_үнэлэгдсэн": done,
        "llm_үнэлэгдээгүй": (len(rows) - done) if has_llm else None,
        "матриц": {"ангилал": PROFILES, "llm": confusion(rows, "llm") if has_llm else None, "baseline": confusion(rows, "baseline")},
        "хэсгүүд": [
            section("Бүгд", rows),
            section(f"P01–P{TEST_FROM - 1} (хөгжүүлэлт)", [r for r in rows if r["олонлог"] == "хөгжүүлэлт"]),
            section(f"P{TEST_FROM}–P30 (эцсийн шалгалт)", [r for r in rows if r["олонлог"] == "шалгалт"]),
        ],
    }


def rag_eval() -> dict | None:
    """rag_eval.py-ийн үр дүн (eval/rag_results.csv)."""
    path = EVAL / "rag_results.csv"
    if not path.exists():
        return None
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    answered = [r for r in rows if r.get("төлөв") in ("хариулсан", "кэш")]

    def pct(col):
        vals = [_bool(r.get(col, "")) for r in answered]
        vals = [v for v in vals if v is not None]
        if not vals:
            return None
        return {"зөв": sum(vals), "нийт": len(vals), "хувь": round(sum(vals) / len(vals), 3)}

    return {"файл": "eval/rag_results.csv", "огноо": _when(path), "нийт": len(rows),
            "хариулсан": len(answered), "хариулаагүй": len(rows) - len(answered),
            "хайлт_зөв": pct("хайлт_зөв"), "иш_зөв": pct("иш_зөв"), "сөрөг_зөв": pct("сөрөг_зөв")}


def all_results() -> dict:
    return {"ml": ml(), "llm": llm_eval(), "rag": rag_eval()}
