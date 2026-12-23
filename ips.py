"""Дэлгэрэнгүй IPS: профайлыг тоогоор баталгаажуулж, хуваарилалт, үнэт цаасны төрөл, баримт бичиг гаргана.

LLM ашиглахгүй. Дүрэм бүр ил, тогтмол: ижил оролтод үргэлж ижил гаралт, шалтгаантай нь.
Бүтэц нь CFA Institute-ийн хувь хүний IPS-ийн элементүүдийг дагана (зорилго, эрсдэл, хязгаарлалт,
хуваарилалт, хяналт). Өгөөж таамаглахгүй: зорилгод ХЭРЭГТЭЙ өгөөжийг тооцож, лавлах хүүтэй харьцуулна.
"""
import json
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field

import config

LEVELS = ["Бага", "Дунд", "Өндөр"]
PROFILES = ["Хамгаалалттай", "Тэнцвэртэй", "Өсөлтийн"]
MNT, USD, GOV, CORP, TOP, INTL, GOLD = CLASSES = [
    "Төгрөгийн хадгаламж", "Долларын хадгаламж", "Засгийн газрын бонд", "Компанийн бонд",
    "МХБ ТОП-20", "Гадаад индексийн ETF", "Алт"]

# Суурь загвар багц (жишээ, хувиар)
BASE = {
    "Хамгаалалттай": {MNT: 55, GOV: 30, USD: 10, GOLD: 5},
    "Тэнцвэртэй": {MNT: 25, GOV: 25, CORP: 10, USD: 10, TOP: 15, INTL: 10, GOLD: 5},
    "Өсөлтийн": {MNT: 10, GOV: 15, CORP: 10, USD: 10, TOP: 25, INTL: 20, GOLD: 10},
}

# Хувь бүрийн шалтгаан. Эх сурвалжгүй, сургалтын таамаг. README-ийн хүснэгттэй ижил байна (тестээр шалгана).
BASE_NOTE = "Сургалтын таамаг: эдгээр хувийг бид өөрсдөө сонгосон. Эх сурвалж байхгүй, зах зээлийн тоогоор шалгаагүй."
BASE_WHY = {
    "Хамгаалалттай": {
        MNT: "Амархан авна, үнэ нь савлахгүй тул талаас илүүг эзэлнэ. Инфляц хүүнээс өндөр бол худалдан авах чадвар нь буурна.",
        GOV: "Төр төлөх үүрэгтэй тул зээлийн эрсдэл харьцангуй бага. Хүү өсвөл үнэ нь буурдаг тул хадгаламжаас бага авсан.",
        USD: "Төгрөгийн ханш сулрахаас бага зэрэг хамгаална. Ханш буцаж болох тул цөөн хувь.",
        GOLD: "Инфляц, ханшийн эрсдэлийг жаахан тараана. Үнэ нь савладаг тул хамгийн бага.",
    },
    "Тэнцвэртэй": {
        MNT: "Гэнэт хэрэгтэй болоход амархан авах тогтвортой хэсэг. Инфляцад үнэ цэнээ алдаж болох тул дөрөвний нэгээр хязгаарлав.",
        GOV: "Хадгаламжтай нийлээд багцын талыг тогтвортой байлгана. Хүү өсвөл үнэ нь буурна.",
        CORP: "Илүү хүү өгч болох ч компани төлөхгүй байх зээлийн эрсдэлтэй, зарахад удаан тул цөөн хувь.",
        USD: "Төгрөгийн ханш сулрах эрсдэлийг бага зэрэг хуваана.",
        TOP: "Урт хугацаанд инфляцаас илүү өсөх боломж нэмнэ. Зах зээл унахад их буурдаг тул хязгаарлав.",
        INTL: "Нэг улсын зах зээлээс хамаарахгүйн тулд гадаад руу хуваана. Ханшийн хөдөлгөөнөөс мөн хамаарна.",
        GOLD: "Инфляц, ханшийн эрсдэлийг жаахан тараана. Хүү өгдөггүй тул бага.",
    },
    "Өсөлтийн": {
        MNT: "Гэнэтийн хэрэгцээнд амархан авах бага хэсэг. Урт хугацаанд инфляцад үнэ цэнээ алдаж болох тул цөөн.",
        GOV: "Зах зээл унахад багцын уналтыг зөөлрүүлнэ. Хүү өсвөл үнэ нь буурна.",
        CORP: "Хадгаламжаас илүү хүү өгч болно. Компани төлөхгүй байх зээлийн эрсдэлтэй тул нэмж өсгөөгүй.",
        USD: "Төгрөгийн ханш сулрах эрсдэлийг бага зэрэг хуваана.",
        TOP: "Өсөлтийн гол хэсэг. Урт хугацаатай хүн зах зээлийн уналтыг хүлээж өнгөрүүлэх боломжтой тул хамгийн их.",
        INTL: "Өсөлтийн хоёр дахь хэсэг. Нэг улсын зах зээлээс хамаарахыг багасгана, ханшийн хөдөлгөөнөөс хамаарна.",
        GOLD: "Хувьцаа их тул зах зээл, инфляц, ханшийн эрсдэлийг арай илүү тараана.",
    },
}

# Таамаг дүрэм: эх сурвалжаар баталгаажуулаагүй босго. Өөрчлөх бол зөвхөн энд засна.
DEBT_YEARS_MID = 3   # нийт өр / жилийн орлого үүнээс их → чадвар дээд тал нь «Дунд»
DEBT_YEARS_LOW = 6   # үүнээс их → чадвар «Бага»
AGE_MID = 65         # энэ наснаас → чадвар дээд тал нь «Дунд»


class Extracted(BaseModel):
    """/analyze-ийн гаргасан талбарууд."""
    зорилго: str = Field(max_length=600)
    хугацаа_жил: float | None = Field(default=None, ge=0, le=100)
    хөрвөх_чадвар: Literal["Бага", "Дунд", "Өндөр"]
    чадвар: Literal["Бага", "Дунд", "Өндөр"]
    хүсэл: Literal["Бага", "Дунд", "Өндөр"]
    профайл: Literal["Хамгаалалттай", "Тэнцвэртэй", "Өсөлтийн"]
    зөрчил: bool = False
    зөрчлийн_тайлбар: str | None = Field(default=None, max_length=2000)
    тусгай_хязгаарлалт: str | None = Field(default=None, max_length=2000)


Money = Field(default=None, ge=0, le=1e13)


class Details(BaseModel):
    """Хэрэглэгчийн нэмэлт мэдээлэл. Бүгд сонголттой."""
    нас: int | None = Field(default=None, ge=18, le=100)
    сарын_орлого: float | None = Money
    сарын_зарлага: float | None = Money
    нийт_өр: float | None = Money
    хадгаламж: float | None = Money
    зорилтот_дүн: float | None = Money
    эхний_дүн: float | None = Money
    сарын_нэмэлт: float | None = Money
    хугацаа_жил: float | None = Field(default=None, gt=0, le=60)
    ажлын_тогтвортой: Literal["Тогтвортой", "Тогтворгүй"] | None = None
    уналтад: Literal["Бүгдийг зарна", "Хэсгийг зарна", "Хүлээнэ", "Нэмж авна"] | None = None
    туршлага: Literal["Байхгүй", "Бага зэрэг", "Туршлагатай"] | None = None
    зорилгын_валют: Literal["Төгрөг", "Ам.доллар"] = "Төгрөг"
    өнөөдрийн_үнээр: bool = True  # зорилтот дүн өнөөдрийн үнээр бол инфляцаар өсгөж тооцно
    өндөр_хүүтэй_өр: bool = False
    хориг: list[Literal["Компанийн бонд", "Гадаад хөрөнгө", "Тамхи, архи", "Уул уурхай"]] = Field(default=[], max_length=4)


class PlanRequest(BaseModel):
    үр_дүн: Extracted
    нэмэлт: Details = Details()


@lru_cache(maxsize=1)
def market() -> dict:
    return json.loads((config.DATA_DIR / "market.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def instruments() -> list[dict]:
    return json.loads((config.DATA_DIR / "instruments.json").read_text(encoding="utf-8"))


def today_mn() -> date:
    """Улаанбаатарын огноо (UTC+8, зуны цаггүй). Render-ийн сервер UTC-ээр ажилладаг."""
    return datetime.now(timezone(timedelta(hours=8))).date()


def market_age_warning() -> str | None:
    mk = market()
    days = (today_mn() - date.fromisoformat(mk["шинэчилсэн"])).days
    if days <= mk["хуучирах_хоног"]:
        return None
    return f"Лавлах хүү, инфляцын тоо {days} хоногийн өмнөх байна. Шийдвэр гаргахаас өмнө шинэ тоог шалгаарай."


def money(v: float) -> str:
    return f"{round(v):,} ₮"


def years(v: float) -> str:
    return f"{v:g} жил"


# ---------- 1. Профайлыг тоон мэдээллээр баталгаажуулах ----------
def reserve_months(d: Details) -> float | None:
    if d.хадгаламж is None or not d.сарын_зарлага:
        return None
    return d.хадгаламж / d.сарын_зарлага


def ability_facts(d: Details, horizon: float | None) -> tuple[list[str], list[str]]:
    """Оруулсан мэдээллээс чадварыг (хязгаарладаг, хязгаарладаггүй) баримтууд. Босго нь final_profile-тай ижил."""
    weak, ok = [], []
    add = lambda limits, text: (weak if limits else ok).append(text)
    if horizon is not None:
        add(horizon < 5, f"хугацаа {years(horizon)}")
    if (m := reserve_months(d)) is not None:
        add(m < 3, f"нөөц мөнгө {m:.1f} сарын зарлага".replace(".0 ", " "))
    if d.өндөр_хүүтэй_өр:
        weak.append("өндөр хүүтэй өр")
    if d.ажлын_тогтвортой:
        add(d.ажлын_тогтвортой == "Тогтворгүй", f"{d.ажлын_тогтвортой.lower()} орлого")
    if d.сарын_зарлага and d.сарын_орлого is not None and d.сарын_зарлага >= d.сарын_орлого:
        weak.append("орлогоос багагүй зарлага")
    if d.нийт_өр and d.сарын_орлого and d.нийт_өр / (d.сарын_орлого * 12) > DEBT_YEARS_MID:
        weak.append(f"жилийн орлогоос {DEBT_YEARS_MID} дахинаас их өр")
    if d.нас is not None and d.нас >= AGE_MID:
        weak.append(f"{d.нас} нас")
    return weak, ok


def explain_levels(r: Extracted, d: Details, horizon: float | None, ability_notes: list[str], will_notes: list[str]) -> tuple[str, str]:
    """Чадвар, хүслийн шалтгаан, тус бүр 2 өгүүлбэр: текстээс юу уншсан, оруулсан мэдээлэл яаж нөлөөлсөн."""
    first = lambda t: t.split(". ")[0].rstrip(".") + "."  # эцсийн түвшнийг тогтоосон сүүлийн шалтгаан
    weak, ok = ability_facts(d, horizon)
    if ability_notes:
        a = first(ability_notes[-1])
    elif weak:
        a = f"Таны оруулсан мэдээлэл үүнтэй нийцнэ: {', '.join(weak[:3])}."
    elif ok:
        text = ", ".join(ok)
        a = text[:1].upper() + text[1:] + (" байгаа ч түвшнийг өсгөхгүй." if r.чадвар == "Бага" else " тул бууруулаагүй.")
    else:
        a = "Хугацаа, зарлага, хадгаламжаа бөглөвөл тоогоор шалгана."
    if will_notes:
        w = first(will_notes[-1])
    elif d.уналтад is None:
        w = "20% уналтад яахаа сонговол давхар шалгана."
    else:
        said = f"20% уналтад {d.уналтад.lower()} гэсэн"
        w = said + (" нь үүнтэй нийцнэ." if "зарна" in d.уналтад else " ч түвшнийг өсгөхгүй." if r.хүсэл == "Бага" else " тул бууруулаагүй.")
    return f"Текстээс чадварыг «{r.чадвар}» гэж уншсан. {a}", f"Текстээс хүслийг «{r.хүсэл}» гэж уншсан. {w}"


def final_profile(r: Extracted, d: Details, horizon: float | None) -> dict:
    """Чадвар, хүсэл тус бүрийг зөвхөн БУУРУУЛЖ болно. Эцсийн профайл = хоёрын бага нь."""
    ability, will = LEVELS.index(r.чадвар), LEVELS.index(r.хүсэл)
    base = min(ability, will, PROFILES.index(r.профайл))
    notes = []

    def cap(cur: int, to: int, why: str) -> int:
        if cur > to:
            notes.append(why)
            return to
        return cur

    if horizon is None:
        ability = cap(ability, 1, "Хугацаа тодорхойгүй тул чадвар «Дунд»-аас дээш гарахгүй.")
    elif horizon <= 3:
        ability = cap(ability, 0, f"Хугацаа {years(horizon)} (3 жил ба түүнээс бага) тул чадвар «Бага».")
    elif horizon < 5:
        ability = cap(ability, 1, f"Хугацаа {years(horizon)} (5 жилд хүрэхгүй) тул чадвар «Дунд»-аас дээш гарахгүй.")
    m = reserve_months(d)
    if m is not None and m < 1:
        ability = cap(ability, 0, "Нөөц мөнгө 1 сарын зарлагад хүрэхгүй тул чадвар «Бага».")
    elif m is not None and m < 3:
        ability = cap(ability, 1, f"Нөөц мөнгө {m:.1f} сарын зарлагатай тэнцэж байгаа тул чадвар «Дунд»-аас дээш гарахгүй.")
    if d.өндөр_хүүтэй_өр:
        ability = cap(ability, 0, "Өндөр хүүтэй өртэй тул чадвар «Бага». Эхлээд өрөө бууруулна.")
    if d.ажлын_тогтвортой == "Тогтворгүй":
        ability = cap(ability, 1, "Орлого тогтворгүй тул чадвар «Дунд»-аас дээш гарахгүй.")
    # Доорх гурвын босго нь таамаг дүрэм. Мэдээлэл дутуу бол алгасна.
    if d.сарын_зарлага and d.сарын_орлого is not None and d.сарын_зарлага >= d.сарын_орлого:
        ability = cap(ability, 0, "Сарын зарлага орлогоос багагүй тул чадвар «Бага» (таамаг дүрэм).")
    if d.нийт_өр and d.сарын_орлого:
        debt_years = d.нийт_өр / (d.сарын_орлого * 12)
        if debt_years > DEBT_YEARS_LOW:
            ability = cap(ability, 0, f"Нийт өр жилийн орлогоос {DEBT_YEARS_LOW} дахинаас их тул чадвар «Бага» (таамаг дүрэм).")
        elif debt_years > DEBT_YEARS_MID:
            ability = cap(ability, 1, f"Нийт өр жилийн орлогоос {DEBT_YEARS_MID} дахинаас их тул чадвар «Дунд»-аас дээш гарахгүй (таамаг дүрэм).")
    if d.нас is not None and d.нас >= AGE_MID:
        ability = cap(ability, 1, f"Нас {AGE_MID} ба түүнээс дээш тул чадвар «Дунд»-аас дээш гарахгүй (таамаг дүрэм).")
    n_ability = len(notes)  # үүнээс хойшхи шалтгаан нь хүслийнх
    if d.уналтад == "Бүгдийг зарна":
        will = cap(will, 0, "20% уналтад бүгдийг зарна гэсэн тул хүсэл «Бага».")
    elif d.уналтад == "Хэсгийг зарна":
        will = cap(will, 1, "20% уналтад хэсгийг зарна гэсэн тул хүсэл «Дунд»-аас дээш гарахгүй.")

    ability_why, will_why = explain_levels(r, d, horizon, notes[:n_ability], notes[n_ability:])
    final = min(ability, will, base)
    return {"профайл": PROFILES[final], "түвшин": final, "чадвар": LEVELS[ability], "хүсэл": LEVELS[will],
            "чадварын_тайлбар": ability_why, "хүслийн_тайлбар": will_why,
            "анхны_профайл": r.профайл, "өөрчлөгдсөн": PROFILES[final] != r.профайл, "шалтгаан": notes}


# ---------- 2. Зорилгод хэрэгтэй өгөөж ----------
def future_value(pv: float, pmt: float, n: int, i: float) -> float:
    if abs(i) < 1e-12:
        return pv + pmt * n
    g = (1 + i) ** n
    return pv * g + pmt * (g - 1) / i


def required_return(goal: float, pv: float, pmt: float, yrs: float) -> float | None:
    """Зорилтот дүнд хүрэхэд хэрэгтэй жилийн өгөөж (%). None = боломжгүй / 1000%-иас их."""
    n = max(1, round(yrs * 12))
    if pv + pmt * n >= goal:
        return 0.0
    if pv <= 0 and pmt <= 0:
        return None
    lo, hi = 0.0, 11 ** (1 / 12) - 1
    if future_value(pv, pmt, n, hi) < goal:
        return None
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if future_value(pv, pmt, n, mid) < goal else (lo, mid)
    return ((1 + hi) ** 12 - 1) * 100


def goal_check(d: Details, horizon: float | None, invest: float | None) -> dict | None:
    """invest: нөөц санг хассаны дараа хөрөнгө оруулах дүн (хуваарилалттай ижил)."""
    if not d.зорилтот_дүн or horizon is None or horizon <= 0:
        return None
    mk = market()
    pv, pmt, n = invest or 0, d.сарын_нэмэлт or 0, max(1, round(horizon * 12))
    net = mk["хадгаламж_12сар"]["тооцоонд"] * (1 - mk["хүүгийн_татвар"] / 100)
    high, infl = mk["өндөр_өгөөжийн_босго"]["утга"], mk["инфляцын_таамаг"]["утга"]
    goal_infl = d.зорилтот_дүн * (1 + infl / 100) ** horizon
    need_plain = required_return(d.зорилтот_дүн, pv, pmt, horizon)
    need_infl = required_return(goal_infl, pv, pmt, horizon)
    # Дүгнэлт, өнгө, сарын хуримтлал бүгд нэг зорилтоос гарна
    goal, need = (goal_infl, need_infl) if d.өнөөдрийн_үнээр else (d.зорилтот_дүн, need_plain)

    i = (1 + net / 100) ** (1 / 12) - 1
    gap = goal - pv * (1 + i) ** n
    pmt_need = max(0.0, gap * i / ((1 + i) ** n - 1))
    if need == 0:
        code, text = "хүрнэ", "Өөрийн хуримтлал дангаараа зорилтот дүнд хүрнэ. Эрсдэл нэмэх шаардлагагүй."
    elif need is not None and need <= net:
        code, text = "боломжтой", "Хэрэгтэй өгөөж хадгаламжийн лавлах хүүнээс (татварын дараа) хэтрэхгүй байна."
    elif need is not None and need <= high:
        code, text = "эрсдэлтэй", "Хадгаламжийн хүүгээр хүрэхгүй. Эрсдэл нэмэхээс өмнө хуримтлалаа нэмэх, хугацаагаа сунгахыг бодоорой."
    else:
        code, text = "бодит_бус", "Энэ өгөөжид найдах нь бодит бус. Дүн, хугацаа, хуримтлалынхаа аль нэгийг өөрчлөх хэрэгтэй."
    rounded = lambda v: None if v is None else round(v, 1)
    return {
        "зорилтот_дүн": d.зорилтот_дүн, "өнөөдрийн_үнээр": d.өнөөдрийн_үнээр, "тооцсон_дүн": round(goal), "өөрийн_хуримтлал": pv + pmt * n,
        "хэрэгтэй_өгөөж": rounded(need), "инфляцгүй_өгөөж": rounded(need_plain),
        "инфляцтай_дүн": round(goal_infl), "инфляцтай_өгөөж": rounded(need_infl),
        "инфляцын_таамаг": infl, "лавлах_хүү_татварын_дараа": round(net, 1),
        "хэрэгтэй_сарын_хуримтлал": round(pmt_need, -3), "код": code, "дүгнэлт": text,
    }


# ---------- 3. Нөөц сан, хөрөнгө оруулах дүн ----------
def reserve_plan(d: Details) -> dict | None:
    if not d.сарын_зарлага:
        return None
    months = 6 if d.ажлын_тогтвортой == "Тогтворгүй" else 3
    target = months * d.сарын_зарлага
    out = {"сар": months, "зорилт": target, "байгаа": d.хадгаламж, "дутуу": None, "чөлөөт": None}
    if d.хадгаламж is not None:
        out |= {"дутуу": max(0, target - d.хадгаламж), "чөлөөт": max(0, d.хадгаламж - target)}
    return out


# ---------- 4. Хуваарилалт ----------
def allocate(profile: str, r: Extracted, d: Details, horizon: float | None) -> tuple[dict, list[str]]:
    mix = {c: BASE[profile].get(c, 0) for c in CLASSES}
    notes = []

    def move(src: str, dst: str, amount: float, why: str):
        amount = min(mix[src], amount)
        if amount > 0:
            mix[src] -= amount
            mix[dst] += amount
            if why not in notes:
                notes.append(why)

    if horizon is None:
        why = "Хугацаа тодорхойгүй тул хувьцаа, ETF-ийг хасаж бонд, хадгаламжид шилжүүлэв."
        move(TOP, GOV, 100, why)
        move(INTL, MNT, 100, why)
        move(GOLD, MNT, 100, why)  # алтыг алтны ETF-ээр авдаг
    if horizon is not None and horizon <= 3:
        why = f"Хугацаа {years(horizon)} тул хувьцаа, алт, компанийн бондыг хасаж хадгаламжид шилжүүлэв."
        for c in (TOP, INTL, GOLD, CORP):
            move(c, MNT, 100, why)
    elif horizon is not None and horizon < 5:
        why = f"Хугацаа {years(horizon)} (5 жилд хүрэхгүй) тул хувьцаа, ETF-ийн хэсгийг бонд, хадгаламжид шилжүүлэв."
        move(TOP, GOV, 100, why)
        move(INTL, MNT, 100, why)
    if horizon is not None and horizon <= 1:
        move(GOV, MNT, 10, "1 жилийн дотор хэрэгтэй тул бондын жинг бууруулав.")
        if d.зорилгын_валют == "Төгрөг":
            move(USD, MNT, 100, "Төгрөгийн төлбөрт бэлдэж байгаа тул ханшийн эрсдэлийг хасав.")
    if horizon is not None and horizon < 0.5:
        why = "Хагас жилийн дотор хэрэгтэй тул бүгдийг төгрөгийн хадгаламжид байршуулав."
        move(GOV, MNT, 100, why)
        move(USD, MNT, 100, why)
    if r.хөрвөх_чадвар == "Өндөр":
        move(CORP, MNT, 100, "Мөнгө хурдан хэрэг болж магадгүй тул компанийн бондыг хасав.")
    if "Компанийн бонд" in d.хориг:
        move(CORP, GOV, 100, "Таны хоригийн дагуу компанийн бондыг хасав.")
    elif d.туршлага == "Байхгүй":
        move(CORP, GOV, 5, "Туршлагагүй тул компанийн бондын жинг бууруулж, Засгийн газрын бонд нэмэв.")
    if "Гадаад хөрөнгө" in d.хориг:
        why = "Таны хоригийн дагуу гадаад ETF, долларын хадгаламжийг хасав."
        move(INTL, GOV, 100, why)
        if d.зорилгын_валют == "Төгрөг":
            move(USD, MNT, 100, why)
    if d.зорилгын_валют == "Ам.доллар" and (horizon is None or horizon >= 0.5):
        why = "Зорилго доллараар тул долларын хадгаламжийн жинг нэмэв."
        move(MNT, USD, 20, why)
        move(GOV, USD, 10, why)
    return mix, notes


STRESS_NOTE = "Таамаг, прогноз биш. Хувилбар бүрийг тусад нь, нэг удаагийн өөрчлөлтөөр тооцов. Хүү, ногдол ашиг, шимтгэл ороогүй."


def stress_tests(mix: dict, invest: float | None, horizon: float | None, currency: str) -> list[dict]:
    """Хувилбар бүрийн багцад үзүүлэх нөлөө (% ба ₮). Таамаг нь data/market.json-д."""
    out = []
    for s in market()["стресс_хувилбар"]["хувилбарууд"]:
        size, note, parts = s["хэмжээ"], s["тайлбар"], []
        # Төгрөг 15% үнэгүйдвэл доллар төгрөгөөр 1/0.85 − 1 = 17.6% үнэтэй болно (15% биш)
        shock = (1 / (1 - size / 100) - 1) * 100 if s["төрөл"] == "ханш" else -size
        for c in CLASSES:
            k = s["ангилал"][c]["мэдрэмж"]
            if s["төрөл"] == "хүү" and horizon is not None:
                k = min(k, horizon)  # зорилгын хугацаанаас урт бонд авахгүй
            if mix[c]:
                parts.append({"ангилал": c, "өөрчлөлт": round(shock * k, 1) + 0.0, "нөлөө": mix[c] * shock * k / 100,
                              "тайлбар": s["ангилал"][c]["тайлбар"]})
        total = sum(p.pop("нөлөө") for p in parts)
        if s["төрөл"] == "ханш" and currency == "Ам.доллар":
            note += f" Зорилго тань доллараар тул төгрөгөөр тооцсон зорилтот дүн мөн {shock:.1f}% өснө."
        out.append({"id": s["id"], "нэр": s["нэр"], "хувь": round(total, 1) + 0.0,
                    "дүн": round(invest * total / 100) if invest else None, "тайлбар": note, "ангилал": parts})
    return out


def band(pct: float) -> list[int]:
    """Зөвшөөрөгдөх хүрээ: зорилтот жингийн 20%, дор хаяж ±2, дээд тал нь ±5 пункт."""
    w = max(2, min(5, round(pct * 0.2)))
    return [max(0, round(pct - w)), min(100, round(pct + w))]


# ---------- 5. Үнэт цаасны төрөл ----------
def judge(ins: dict, mix: dict, level: int, r: Extracted, d: Details, horizon: float | None) -> dict:
    bad, limited, good = [], [], []
    cls = ins["ангилал"]
    if cls is None:
        bad.append("Алдагдлын эрсдэл нь энэ IPS-ийн хүрээнээс гадуур.")
    else:
        if horizon is None and cls in (TOP, INTL, GOLD):
            bad.append("Хугацаа тодорхойгүй тул оруулаагүй. Хугацаагаа тогтоовол дахин тооцно.")
        elif horizon is not None and horizon < ins["доод_хугацаа"]:
            bad.append(f"Дор хаяж {years(ins['доод_хугацаа'])} байршуулах хэрэгтэй, таны хугацаа {years(horizon)}.")
        elif horizon is not None and ins["доод_хугацаа"] > 0:
            good.append(f"Таны хугацаа ({years(horizon)}) хангалттай.")
        if level + 1 < ins["доод_түвшин"]:
            bad.append(f"{PROFILES[ins['доод_түвшин'] - 1]} профайлаас эхэлж тохирно, таных {PROFILES[level]}.")
        else:
            good.append(f"{PROFILES[level]} профайлын эрсдэлийн хүрээнд багтана.")
        if r.хөрвөх_чадвар == "Өндөр" and ins["хөрвөх"] == "Бага":
            bad.append("Танд мөнгө хурдан хэрэгтэй болж магадгүй, үүнийг зарахад хэцүү.")
        if cls in mix and mix[cls] == 0 and not bad:
            bad.append("Таны хуваарилалтад энэ ангилал ороогүй.")
        if ins.get("туршлага") and d.туршлага != "Туршлагатай":
            limited.append("Туршлага шаардана. Эхлээд сан, ETF, олон хувьцааны багцаар эхэлнэ.")
        if ins["id"] == "top20" and {"Тамхи, архи", "Уул уурхай"} & set(d.хориг):
            names = " / ".join(x for x in d.хориг if x in ("Тамхи, архи", "Уул уурхай"))
            limited.append(f"«{names}» салбарын компанийг багцаас хасаж сонгоно.")
        if ins["id"] == "gov_long" and horizon is not None:
            if horizon < 10:
                limited.append(f"Дуусах хугацаа нь {years(horizon)}ээс хэтрэхгүй цувралыг л сонгоно.")
        if horizon is None and ins["доод_хугацаа"] >= 3:
            limited.append("Хугацаа тодорхойгүй байна. Хугацаагаа тогтоосны дараа шийднэ.")
    status = "Тохиромжгүй" if bad else "Нөхцөлтэй" if limited else "Тохиромжтой"
    out = {k: ins.get(k) for k in ("id", "нэр", "ангилал", "эрсдэл", "хөрвөх", "юу", "эрсдэлүүд", "хаанаас", "лавлах", "холбоос")}
    return out | {"төлөв": status, "шалтгаан": bad or limited + good}


# Нэг ангилалд хэд хэдэн хэрэгсэл багтвал хувийг эхнийхэд нь өгнө (давхар тоологдохоос сэргийлнэ)
def pick(mix: dict, level: int, r: Extracted, d: Details, horizon: float | None, invest: float | None,
         res: dict | None) -> list[dict]:
    items = [judge(i, mix, level, r, d, horizon) for i in instruments()]
    ok = {i["id"]: i for i in items if i["төлөв"] != "Тохиромжгүй"}
    share = {"term_mnt": mix[MNT], "term_usd": mix[USD], "corp_public": mix[CORP], "top20": mix[TOP],
             "intl_etf": mix[INTL], "gold_etf": mix[GOLD]}
    if "gov_long" in ok and "gov_short" in ok:
        share["gov_long"] = round(mix[GOV] * 0.6)
        share["gov_short"] = mix[GOV] - share["gov_long"]
    else:
        share["gov_short"] = mix[GOV]
    for i in items:
        pct = share.get(i["id"], 0) if i["id"] in ok else 0
        i["хувь"] = pct
        i["дүн"] = round(invest * pct / 100) if invest and pct else None
        if i["id"] == "demand":  # нөөц сан нь багцын хувьд орохгүй, тусдаа дүн
            i["дүн"] = res["зорилт"] if res else None
            i["шалтгаан"] = ["Нөөц сангаа багцаас тусад нь энд байлгана."]
    order = {"Тохиромжтой": 0, "Нөхцөлтэй": 1, "Тохиромжгүй": 2}
    return sorted(items, key=lambda i: (order[i["төлөв"]], -i["хувь"], i["эрсдэл"]))


# ---------- 6. Баримт бичиг ----------
def build(req: PlanRequest) -> dict:
    r, d, mk = req.үр_дүн, req.нэмэлт, market()
    # Текстэд бичсэн хоригийг маягтын сонголттой нэгтгэнэ
    said = (r.тусгай_хязгаарлалт or "").lower()
    for key, words in (("Тамхи, архи", ("тамхи", "архи")), ("Уул уурхай", ("уурхай",))):
        if key not in d.хориг and any(w in said for w in words):
            d = d.model_copy(update={"хориг": [*d.хориг, key]})
    horizon = d.хугацаа_жил if d.хугацаа_жил is not None else r.хугацаа_жил
    fp = final_profile(r, d, horizon)
    mix, tilt = allocate(fp["профайл"], r, d, horizon)
    res = reserve_plan(d)

    invest, warnings = d.эхний_дүн, []
    if horizon is None:
        warnings.append("Хугацаа тодорхойгүй байна. Мөнгө хэдэн жилийн дараа хэрэгтэйг тогтоох хүртэл хувьцаа, ETF оруулаагүй.")
    if invest and res and res["чөлөөт"] is not None and invest > res["чөлөөт"]:
        invest = res["чөлөөт"]
        warnings.append(f"Оруулахаар төлөвлөсөн {money(d.эхний_дүн)}-өөс {res['сар']} сарын нөөц ({money(res['зорилт'])}) "
                        f"тусад нь үлдээвэл хөрөнгө оруулахад {money(invest)} үлдэнэ. Доорх дүнг үүгээр тооцов.")
    goal = goal_check(d, horizon, invest)
    if d.өндөр_хүүтэй_өр:
        warnings.append("Өндөр хүүтэй өрөө эхэлж төлөх нь баталгаагүй өгөөж хөөхөөс илүү найдвартай хэмнэлт.")
    if d.сарын_нэмэлт and d.сарын_орлого and d.сарын_зарлага is not None and d.сарын_нэмэлт > d.сарын_орлого - d.сарын_зарлага:
        warnings.append("Сарын хуримтлал чинь орлого, зарлагын зөрүүнээс их байна. Тоогоо дахин шалгаарай.")
    if horizon is not None and r.хугацаа_жил is not None and abs(horizon - r.хугацаа_жил) >= 1:
        warnings.append(f"Текстэд {years(r.хугацаа_жил)}, маягтад {years(horizon)} гэсэн байна. Маягтын тоог ашиглав.")
    deposit = (invest or 0) * mix[MNT] / 100
    if deposit > mk["хадгаламжийн_даатгал"]:
        warnings.append(f"Хадгаламжийн дүн {money(deposit)} болж байна. Нэг банкинд даатгал {money(mk['хадгаламжийн_даатгал'])} хүртэл тул банкуудад хуваана.")
    if old := market_age_warning():
        warnings.append(old)

    alloc = []
    for c in CLASSES:
        if mix[c]:
            alloc.append({"ангилал": c, "хувь": mix[c], "хүрээ": band(mix[c]) if mix[c] < 100 else [95, 100],
                          "дүн": round(invest * mix[c] / 100) if invest else None})
    basis = [{"ангилал": c, "суурь": BASE[fp["профайл"]].get(c, 0), "хувь": mix[c], "шалтгаан": BASE_WHY[fp["профайл"]][c]}
             for c in CLASSES if c in BASE[fp["профайл"]]]
    stress = round(sum(mix[c] * mk["хямралын_таамаг"][c] for c in CLASSES) / 100, 1)
    items = pick(mix, fp["түвшин"], r, d, horizon, invest, res)
    used = [i["нэр"] for i in items if i["хувь"]]
    banned = [i["нэр"] for i in items if i["төлөв"] == "Тохиромжгүй"]

    risky = mix[TOP] + mix[INTL] + mix[GOLD] + mix[CORP]
    bench = [t for t, on in [
        ("хадгаламжийн хэсэгт 12 сарын хадгаламжийн дундаж хүү", mix[MNT]), ("бондын хэсэгт Засгийн газрын ижил хугацаат бондын өгөөж", mix[GOV] + mix[CORP]),
        ("хувьцааны хэсэгт МХБ ТОП-20 индекс", mix[TOP]), ("гадаад хэсэгт тухайн ETF-ийн дагадаг индекс", mix[INTL])] if on]
    review = "6 сар тутам" if horizon is not None and horizon <= 3 else "Жилд нэг удаа"
    if goal is None:
        ret = [["Хэрэгтэй өгөөж", "Зорилтот дүн, хугацаа, хуримтлалаа оруулбал тооцно"]]
    else:
        pct = lambda v: "Жилд 1000%-иас их буюу тооцох боломжгүй" if v is None else f"Жилд {v:g}%"
        today = goal["өнөөдрийн_үнээр"]
        ret = [
            ["Зорилтот дүн", money(goal["зорилтот_дүн"]) + (" (өнөөдрийн үнээр)" if today else "")],
            *([["Үнийн өсөлттэй дүн", f"{money(goal['тооцсон_дүн'])} (үнэ жилд {goal['инфляцын_таамаг']:g}% өснө гэж таамаглав)"]] if today else []),
            ["Өөрийн хуримтлал", f"{money(goal['өөрийн_хуримтлал'])} (өгөөжгүйгээр)"],
            ["Хэрэгтэй өгөөж", pct(goal["хэрэгтэй_өгөөж"])],
            ["Үнийн өсөлт", f"Тооцохгүй бол: {pct(goal['инфляцгүй_өгөөж'])}" if today else "Оруулсан дүнг ирээдүйн үнээр гэж үзэж, нэмж тооцоогүй"],
            ["Дүгнэлт", goal["дүгнэлт"]],
        ]
        if goal["код"] in ("эрсдэлтэй", "бодит_бус"):
            ret.append(["Өөр хувилбар", f"Хадгаламжийн лавлах хүүгээр ({goal['лавлах_хүү_татварын_дараа']:g}%, татварын дараа) хүрэхийн тулд сард {money(goal['хэрэгтэй_сарын_хуримтлал'])} хуримтлуулна"])
    excl = list(d.хориг)
    legal = "18 нас хүрсэн иргэн өөрийн нэр дээр банк, ҮЦК-д данс нээнэ. ҮЦК нь СЗХ-ны хүчинтэй зөвшөөрөлтэй эсэхийг шалгана"
    steps = []
    if d.өндөр_хүүтэй_өр:
        steps.append("Өндөр хүүтэй өрөө төлж дуусгах хуваарь гаргана.")
    if horizon is None:
        steps.append("Мөнгө хэдэн жилийн дараа хэрэгтэйг тогтооно.")
    if goal and goal["код"] == "бодит_бус":
        steps.append("Зорилтот дүн, хугацаа, сарын хуримтлалынхаа аль нэгийг өөрчилнө.")
    if res:
        steps.append(f"Нөөц сангаа {money(res['зорилт'])} ({res['сар']} сарын зарлага) хүртэл бүрдүүлж, хугацаагүй хадгаламжид байршуулна."
                     if res["дутуу"] else f"Нөөц сандаа {money(res['зорилт'])}-ийг тусад нь үлдээнэ.")
    else:
        steps.append("3–6 сарын зарлагатай тэнцэх нөөц санг тусад нь бүрдүүлнэ.")
    if any(mix[c] for c in (GOV, CORP, TOP, INTL, GOLD)):
        steps.append("СЗХ-ны зөвшөөрөлтэй ҮЦК-ийн шимтгэлийг харьцуулж, үнэт цаасны данс нээнэ.")
    if risky >= 25:
        steps.append("Эрсдэлтэй хэсгийг нэг өдөр биш, 6–12 сард тэнцүү хувааж худалдан авна.")
    if d.сарын_нэмэлт:
        steps.append(f"Сар бүрийн {money(d.сарын_нэмэлт)}-ийг автомат шилжүүлгээр, жин нь хамгийн дутуу ангилалд нэмнэ.")
    steps.append(f"Энэ баримтаа хадгалж, {review.lower()} хянана.")

    sections = [
        {"гарчиг": "Зорилго ба хүрээ", "мөр": [
            ["Санхүүгийн зорилго", r.зорилго],
            ["Баримтын үүрэг", "Зах зээл хөдлөхөд сэтгэл хөдлөлөөр шийдвэр гаргахгүйн тулд урьдчилан тогтоосон дүрэм"],
            ["Эхний хөрөнгө", money(invest) if invest is not None else "Оруулаагүй"],
            ["Сарын нэмэлт", money(d.сарын_нэмэлт) if d.сарын_нэмэлт is not None else "Оруулаагүй"]]},
        {"гарчиг": "Өгөөжийн зорилт", "мөр": ret},
        {"гарчиг": "Эрсдэлийн бодлого", "мөр": [
            ["Эрсдэл даах чадвар", f"{fp['чадвар']}. {fp['чадварын_тайлбар']}"],
            ["Эрсдэл даах хүсэл", f"{fp['хүсэл']}. {fp['хүслийн_тайлбар']}"],
            ["Эцсийн профайл", f"{fp['профайл']} (хоёрын бага нь)"],
            ["Хямралын сорил", f"Таамаг хүнд хувилбарт багц ойролцоогоор {stress:g}% буурна" + (f" (≈{money(invest * stress / 100)})" if invest else "")
             + ". Үүнийг тэвчихгүй бол нэг шат болгоомжтой профайл сонгоно"]]},
        {"гарчиг": "Хязгаарлалт", "мөр": [
            ["Хугацаа", years(horizon) if horizon is not None else "Тодорхойгүй. Огноо тогтоох хэрэгтэй"],
            ["Хөрвөх чадвар", f"{r.хөрвөх_чадвар} хэрэгцээ." + (f" Нөөц сан {money(res['зорилт'])} багцаас гадуур" if res else " Нөөц санг багцаас гадуур байлгана")],
            ["Татвар", f"Хадгаламжийн хүүгийн орлогоос {mk['хүүгийн_татвар']}% суутгана. Үнэт цаасны орлогын татварыг худалдан авахаас өмнө ҮЦК-аас тодруулна"],
            ["Хууль эрх зүй", legal],
            ["Онцгой нөхцөл", "; ".join(filter(None, [r.тусгай_хязгаарлалт, "Хориг: " + ", ".join(excl) if excl else None])) or "Дурдаагүй"]]},
        {"гарчиг": "Хөрөнгийн хуваарилалт", "мөр": [
            [a["ангилал"], f"{a['хувь']:g}% (хүрээ {a['хүрээ'][0]}–{a['хүрээ'][1]}%)" + (f", {money(a['дүн'])}" if a["дүн"] else "")] for a in alloc]},
        {"гарчиг": "Зөвшөөрөх ба хориглох хэрэгсэл", "мөр": [
            ["Ашиглах", "; ".join(used)], ["Ашиглахгүй", "; ".join(banned)],
            ["Төвлөрлийн хязгаар", "Нэг компанийн хувьцаа 5%, нэг компанийн бонд 5%, нэг банкинд даатгалын хязгаар хүртэл"],
            ["Хориотой үйлдэл", "Зээлсэн мөнгөөр хөрөнгө оруулах, СЗХ-ны зөвшөөрөлгүй этгээдэд мөнгө шилжүүлэх"]]},
        {"гарчиг": "Тэнцвэржүүлэх дүрэм", "мөр": [
            ["Хэзээ", f"{review}, эсвэл аль нэг ангилал хүрээнээсээ гарвал"],
            ["Хэрхэн", "Эхлээд шинэ хуримтлалаа дутуу ангилалд нэмнэ. Хүрэлцэхгүй бол илүү гарсан хэсгээс зарна"],
            ["Хугацаа ойртоход", "Зорилгод 3 жил үлдэхээс эхлэн хувьцааны хэсгийг жил бүр хадгаламж, богино бондод шилжүүлнэ" if horizon is None or horizon > 3
             else "Мөнгө хэрэгтэй өдрөөс өмнө дуусах хугацаатай хэрэгсэл сонгоно"]]},
        {"гарчиг": "Хяналт ба хариуцлага", "мөр": [
            ["Хянах давтамж", ("3 сарын дараа (зөрчлөө шийдсэний дараа), цаашид " + review.lower() if r.зөрчил else review)
             + ". Ажил, гэр бүл, орлого өөрчлөгдвөл даруй"],
            ["Харьцуулах үзүүлэлт", (lambda t: t[:1].upper() + t[1:])("; ".join(bench))],
            ["Хариуцах хүн", "Та өөрөө шийднэ. СЗХ-ны зөвшөөрөлтэй зөвлөхөөр хянуулна"],
            ["Өөрчлөх журам", "Зах зээлийн мэдээнээс болж биш, амьдралын нөхцөл өөрчлөгдсөн үед л шинэчилнэ"]]},
    ]
    keys = ["нас", "сарын_орлого", "сарын_зарлага", "хадгаламж", "зорилтот_дүн", "эхний_дүн", "сарын_нэмэлт", "ажлын_тогтвортой", "уналтад", "туршлага"]
    filled = sum(getattr(d, k) is not None for k in keys) + (horizon is not None)
    return {
        "огноо": today_mn().isoformat(), "хугацаа_жил": horizon, "профайл": fp, "зорилгын_шалгалт": goal,
        "нөөц_сан": res, "хөрөнгө_оруулах_дүн": invest, "хуваарилалт": alloc, "хуваарилалтын_шалтгаан": tilt,
        "хувийн_үндэслэл": basis, "үндэслэлийн_тэмдэглэл": BASE_NOTE,
        "хямралын_бууралт": stress, "стресс": stress_tests(mix, invest, horizon, d.зорилгын_валют), "стресс_тэмдэглэл": STRESS_NOTE,
        "үнэт_цаас": items, "анхааруулга": warnings, "алхам": steps, "баримт": sections,
        "бүрэн_байдал": round(filled / (len(keys) + 1) * 100),
        "лавлах": {k: mk[k] for k in ("шинэчилсэн", "бодлогын_хүү", "инфляц", "хадгаламж_12сар")},
    }
