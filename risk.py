"""Эрсдэл даах чадварын загвар: хэрэглэгчийн өгөгдлөөс шинж тооцоод ангилна."""
import json
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd

import config


class RiskError(Exception):
    pass


def settings() -> dict:
    return json.loads((config.BASE_DIR / "risk_settings.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _bundle() -> dict:
    if not config.RISK_MODEL_PATH.exists():
        raise RiskError(f"Загварын файл олдсонгүй: {config.RISK_MODEL_PATH.name}")
    b = joblib.load(config.RISK_MODEL_PATH)
    if not isinstance(b, dict) or "model" not in b or "features" not in b:
        raise RiskError('joblib файлд {"model": ..., "features": [...]} бүтэц алга.')
    return b


OUT_OF_RANGE_MSG = "Оруулсан тоо загварын сурсан хүрээнээс гадуур тул ML оноо найдвартай биш"
NO_HOME_PRICE_MSG = "Өөрийн байртай ч байрны үнээ оруулаагүй тул ML оноо найдвартай биш"


def build_features(inp: dict, s: dict) -> tuple[dict, list[str]]:
    """Сургалтын үеийн аргаар шинжүүдийг тооцно.
    Мөн clip хязгаартаа хүрсэн (сургалтын хүрээнээс гадуур) шинжүүдийн жагсаалтыг буцаана."""
    # сарын орлого → жилийн орлого, сургалтынх шиг доод хязгаар 1 (clip(lower=1))
    income = inp.get("сарын_орлого") or 0  # оруулаагүй (None) бол 0 гэж үзнэ
    annual = max(income * 12, s["income_annual_min"])
    feats = {
        "AGE": inp["нас"],
        "debt_to_income": inp["нийт_өр"] / annual,
        "liq_months": inp["нөөц_мөнгө"] / (annual / 12),
        "nw_to_income": inp["цэвэр_хөрөнгө"] / annual,
        "HOUSECL": s["HOUSECL"]["байртай" if inp["байртай"] else "байргүй"],
        "KIDS": inp["хүүхдийн_тоо"],
        "MARRIED": s["MARRIED"]["гэрлэсэн" if inp["гэрлэсэн"] else "гэрлээгүй"],
        "EDCL": s["EDCL"][inp["боловсрол"]],
    }
    reasons = []
    if income <= 0:
        reasons.append("сарын орлого 0 эсвэл оруулаагүй")
    for name, (lo, hi) in s["clip"].items():
        if lo is None or hi is None:
            raise RiskError(f"'{name}'-ийн clip утга тохируулаагүй байна (risk_settings.json).")
        v = feats[name]
        guard = s["guard_bounds"].get(name, [])
        if "max" in guard and v >= hi:
            reasons.append(f"{name} дээд хязгаартаа ({hi}) хүрсэн")
        if "min" in guard and v <= lo:
            reasons.append(f"{name} доод хязгаартаа ({lo}) хүрсэн")
        feats[name] = float(np.clip(v, lo, hi))
    return feats, reasons


def score(inp: dict) -> dict:
    s = settings()
    feats, reasons = build_features(inp, s)
    shown = {k: round(v, 4) if isinstance(v, float) else v for k, v in feats.items()}
    b = _bundle()
    model, cols = b["model"], b["features"]
    X = pd.DataFrame([[feats[c] for c in cols]], columns=cols)  # сургалтын дарааллаар

    probs = model.predict_proba(X)[0]
    label = lambda c: s.get("class_labels", {}).get(str(c), str(c))
    by_class = {label(c): round(float(p), 4) for c, p in zip(model.classes_, probs)}
    top = max(by_class, key=by_class.get)
    out = {
        "out_of_range": bool(reasons),
        "ангилал": top,
        "магадлал": by_class[top],
        "бүх_магадлал": by_class,
        "шинжүүд": shown,
    }
    if reasons:  # оноог буцаана, гэхдээ найдваргүй гэж тэмдэглэнэ — UI саарал харуулна
        out |= {"тайлбар": OUT_OF_RANGE_MSG, "шалтгаан": reasons}
    elif inp["байртай"] and not inp.get("бусад_хөрөнгө"):
        # Байрны үнэгүй бол цэвэр хөрөнгө дутуу тооцогдоно: мөн адил саарал харуулна
        out |= {"out_of_range": True, "тайлбар": NO_HOME_PRICE_MSG, "шалтгаан": ["байрны үнэ оруулаагүй"]}
    return out
