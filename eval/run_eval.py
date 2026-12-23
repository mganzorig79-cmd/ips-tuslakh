"""IPS профайлын ангиллыг үнэлнэ: (1) түлхүүр үгийн baseline, (2) extract.py (Gemini).

Ажиллуулах (төслийн хавтаснаас). Gemini-ийн амжилттай хариу eval/llm_cache.json-д хадгалагдана:
    .venv/bin/python eval/run_eval.py                  # хоёулаа
    .venv/bin/python eval/run_eval.py --baseline-only  # Gemini-гүй
"""
import argparse
import csv
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
import extract  # noqa: E402

LABELS = ["Хамгаалалттай", "Тэнцвэртэй", "Өсөлтийн"]
COL_ID, COL_TEXT = "ID", "Хэрэглэгчийн бичсэн текст"
COL_PROFILE, COL_CONFLICT = "Зөв: эрсдэлийн профайл", "Зөв: зөрчилтэй эсэх"
TEST_FROM = 21  # P21–P30 = эцсийн шалгалтын олонлог


# ---------- Туслах ----------
def to_bool(v) -> bool:
    return str(v).strip().lower() in {"тийм", "true", "1", "yes", "зөрчилтэй", "байгаа"}


def id_num(pid: str) -> int:
    m = re.search(r"\d+", pid)
    return int(m.group()) if m else 0


# ---------- (1) Baseline: түлхүүр үгийн энгийн дүрэм ----------
SAFE_WORDS = ["алдахаас", "айдаг", "айна", "эрсдэлгүй", "эрсдэл бага", "найдвартай",
              "баталгаатай", "хадгаламж", "тогтворгүй", "өртэй", "сандар", "тэтгэвэрт гарах гэж"]
GROWTH_WORDS = ["өсөлт", "өсгө", "өндөр өгөөж", "хувьцаа", "эрсдэл даа", "сандрахгүй",
                "урт хугацаа", "тогтвортой", "крипто"]
AGGRESSIVE_WORDS = ["хурдан", "2 дахин", "хоёр дахин", "өндөр өгөөж", "хувьцаа", "крипто", "баяж"]
CAUTION_WORDS = ["алдахаас", "айдаг", "айна", "тогтворгүй", "өртэй", "эрсдэлгүй"]


def horizon_years(text: str):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*жил", text)
    return float(m.group(1).replace(",", ".")) if m else None


def baseline(text: str) -> tuple[str, bool]:
    t = text.lower()
    yrs = horizon_years(t)
    score = sum(w in t for w in GROWTH_WORDS) - sum(w in t for w in SAFE_WORDS)
    if yrs is not None:
        score += 1 if yrs >= 10 else (-1 if yrs <= 3 else 0)
    profile = "Өсөлтийн" if score > 0 else "Хамгаалалттай" if score < 0 else "Тэнцвэртэй"

    wants_risk = any(w in t for w in AGGRESSIVE_WORDS)
    limited = (yrs is not None and yrs <= 3) or any(w in t for w in CAUTION_WORDS)
    return profile, wants_risk and limited


# ---------- (2) extract.py ----------
CACHE_PATH = ROOT / "eval" / "llm_cache.json"


class QuotaExceeded(Exception):
    pass


def is_quota_error(e: Exception) -> bool:
    msg = str(e).lower()
    return getattr(e, "code", None) == 429 or "resource_exhausted" in msg or "quota" in msg


def is_daily_quota(msg: str) -> bool:
    return "PerDay" in msg or "per day" in msg.lower()


def daily_reset_text(msg: str) -> str:
    """Өдрийн хязгаар Номхон далайн цагаар шөнө 00:00-д шинэчлэгддэг
    (Улаанбаатарт ихэвчлэн 16:00). 10 минутын нөөцтэйгөөр хэлнэ."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    pt = datetime.now(ZoneInfo("America/Los_Angeles"))
    reset = (pt + timedelta(days=1)).replace(hour=0, minute=10, second=0, microsecond=0)
    local = reset.astimezone()  # компьютерийн цагийн бүс
    day = "маргааш" if local.date() > datetime.now().astimezone().date() else "өнөөдөр"
    return f"Өдрийн хязгаар дууслаа, {day} {local:%H:%M}-аас хойш дахин ажиллуул"


def quota_summary(msg: str) -> str:
    """429-ийн мессежээс хязгаарын төрөл, хэмжээ, дахин эхлэх хугацааг гаргана."""
    qid = re.search(r"'quotaId': '([^']*)'", msg)
    val = re.search(r"'quotaValue': '([^']*)'", msg)
    delay = re.search(r"'retryDelay': '(\d+)s'", msg)
    kind = ("Өдрийн хязгаар дууссан" if qid and "PerDay" in qid.group(1)
            else "Минутын хязгаарт хүрсэн" if qid and "PerMinute" in qid.group(1)
            else "Хязгаарт хүрсэн (429)")
    out = kind
    if val:
        unit = "токен" if qid and "Tokens" in qid.group(1) else "хүсэлт"
        out += f" — {val.group(1)} {unit}"
    if delay:
        sec = int(delay.group(1))
        out += f", {sec // 3600} цаг {sec % 3600 // 60} минутын дараа шинэчлэгдэнэ"
    return out + (f" [{qid.group(1)}]" if qid else "")


def save_date(out: Path) -> None:
    """Үнэлгээ хийсэн огноог (Улаанбаатарын цагаар) үр дүнгийн хажууд хадгална: /results үүнийг харуулна."""
    path = out.parent / "dates.json"
    dates = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    dates[out.name] = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    path.write_text(json.dumps(dates, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cache_key(text: str) -> str:
    """Текст, загвар, дүрэм өөрчлөгдвөл кэш хүчингүй болно."""
    rules = (ROOT / "rules.txt").read_text(encoding="utf-8")
    raw = "\n".join([config.GEMINI_MODEL, rules, extract.PROMPT, text])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def load_cache() -> dict:
    return json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}


def save_cache(cache: dict):
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def llm(text: str) -> tuple[dict | None, str]:
    """(үр_дүн, алдаа). Quota алдаа гарвал QuotaExceeded шиднэ."""
    try:
        return extract.analyze(text, attempts=1)["үр_дүн"], ""
    except Exception as e:
        if is_quota_error(e):
            raise QuotaExceeded(str(e)) from e
        return None, f"{type(e).__name__}: {e}"[:300]


# ---------- Үнэлгээ ----------
def metrics(rows, who):
    if who == "llm":  # үнэлэгдээгүй профайлыг тооцохгүй
        rows = [r for r in rows if r["llm_төлөв"] in ("үнэлэгдсэн", "кэш")]
    if not rows:
        return None
    yp = [r["зөв_профайл"] for r in rows]
    pp = [r[f"{who}_профайл"] for r in rows]
    yc = [r["зөв_зөрчил"] for r in rows]
    pc = [r[f"{who}_зөрчил"] for r in rows]
    return {
        "accuracy": accuracy_score(yp, pp),
        "macro_f1": f1_score(yp, pp, labels=LABELS, average="macro", zero_division=0),
        "recall": recall_score(yc, pc, zero_division=0) if any(yc) else float("nan"),
        "precision": precision_score(yc, pc, zero_division=0) if any(pc) else float("nan"),
        "n": len(rows), "n_conf": sum(yc),
        "зөв_зөрчил": sum(a and b for a, b in zip(yc, pc)), "таасан_зөрчил": sum(pc),
    }


def report(title, rows, use_llm):
    print(f"\n=== {title} ===")
    print(f"{'Арга':<26}{'Үнэлэгдсэн':>11}{'Accuracy':>10}{'Macro F1':>10}{'Зөрчил recall':>16}")
    done = [r for r in rows if r.get("llm_төлөв") in ("үнэлэгдсэн", "кэш")]
    lines = [("Baseline (бүгд)", rows, "baseline")]
    if use_llm:
        # Шударга харьцуулалт: baseline-ийг LLM-тэй яг ижил профайлууд дээр
        lines += [("Baseline (LLM-тэй ижил)", done, "baseline"), ("LLM", rows, "llm")]
    for name, rr, who in lines:
        m = metrics(rr, who)
        if not m:
            print(f"{name:<26}{'0/' + str(len(rows)):>11}   — үнэлэгдсэн профайл алга")
            continue
        rec = "—" if m["recall"] != m["recall"] else f"{m['recall']:.2f}"
        print(f"{name:<26}{str(m['n']) + '/' + str(len(rows)):>11}{m['accuracy']:>10.2f}"
              f"{m['macro_f1']:>10.2f}{rec:>8} ({m['n_conf']} зөрчил)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=ROOT / "eval" / "profiles.csv", type=Path)
    ap.add_argument("--out", default=ROOT / "eval" / "results.csv", type=Path)
    ap.add_argument("--sleep", default=13.0, type=float, help="Gemini дуудлага хоорондын хүлээлт (сек)")
    ap.add_argument("--baseline-only", action="store_true")
    ap.add_argument("--allow-draft-rules", action="store_true")
    a = ap.parse_args()

    use_llm = not a.baseline_only
    if use_llm and "ТҮР ДҮРЭМ" in (ROOT / "rules.txt").read_text(encoding="utf-8"):
        if not a.allow_draft_rules:
            sys.exit("rules.txt-д жинхэнэ 'Шошголох дүрэм' ороогүй байна — LLM-ийн үр дүн утгагүй болно.\n"
                     "Дүрмээ оруулна уу, эсвэл --baseline-only / --allow-draft-rules ашиглана уу.")
        print("⚠️  Түр дүрмээр ажиллаж байна — LLM-ийн үр дүнг жинхэнэ гэж бүү үз.")

    with open(a.csv, encoding="utf-8-sig", newline="") as f:
        src = list(csv.DictReader(f))
    missing = {COL_ID, COL_TEXT, COL_PROFILE, COL_CONFLICT} - set(src[0] if src else {})
    if missing:
        sys.exit(f"CSV-д дараах багана алга: {missing}")

    rows = [{"ID": r[COL_ID].strip(), "текст": r[COL_TEXT],
             "олонлог": "шалгалт" if id_num(r[COL_ID]) >= TEST_FROM else "хөгжүүлэлт",
             "зөв_профайл": r[COL_PROFILE].strip(), "зөв_зөрчил": to_bool(r[COL_CONFLICT])}
            for r in src]
    for row in rows:
        row["baseline_профайл"], row["baseline_зөрчил"] = baseline(row["текст"])
        if use_llm:
            row.update(llm_профайл="", llm_зөрчил="", llm_төлөв="үнэлэгдээгүй", llm_алдаа="")

    quota_msg = ""
    if use_llm:
        cache, called = load_cache(), 0
        try:
            for row in rows:
                key = cache_key(row["текст"])
                hit = cache.get(row["ID"])
                if hit and hit["key"] == key:
                    res, row["llm_төлөв"] = hit["үр_дүн"], "кэш"
                else:
                    if called:
                        time.sleep(a.sleep)  # минутад 5 хүсэлтийн хязгаар
                    called += 1
                    res, err = llm(row["текст"])
                    if res is None:
                        row["llm_алдаа"] = err
                        print(f"{row['ID']}: үнэлэгдээгүй — {err}", flush=True)
                        continue
                    row["llm_төлөв"] = "үнэлэгдсэн"
                    cache[row["ID"]] = {"key": key, "үр_дүн": res}
                    save_cache(cache)  # амжилттай бүрийг даруй хадгална
                row["llm_профайл"], row["llm_зөрчил"] = res["профайл"], bool(res["зөрчил"])
                mark = "✓" if row["llm_профайл"] == row["зөв_профайл"] else "✗"
                print(f"{row['ID']}: {mark} LLM={row['llm_профайл']}  зөв={row['зөв_профайл']}"
                      f"{'  (кэш)' if row['llm_төлөв'] == 'кэш' else ''}", flush=True)
        except QuotaExceeded as e:
            quota_msg = str(e)
        except KeyboardInterrupt:
            quota_msg = "гараар зогсоосон (Ctrl+C)"

    with open(a.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[k for k in rows[0] if k != "текст"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    save_date(a.out)
    print(f"\nҮр дүн хадгалагдлаа: {a.out}")
    if use_llm:
        print(f"LLM кэш: {CACHE_PATH} ({len(load_cache())} профайл)")

    if quota_msg:
        if "гараар" in quota_msg:
            print(f"\n⛔ Зогслоо: {quota_msg}.")
        else:
            print(f"\n⛔ {quota_summary(quota_msg)}. Дахин оролдохгүйгээр зогслоо.")
        print("   Дараа дахин ажиллуулахад кэштэй профайлуудыг алгасаад үргэлжилнэ.")
    if use_llm:
        n_err = sum(bool(r["llm_алдаа"]) for r in rows)
        n_left = sum(r["llm_төлөв"] == "үнэлэгдээгүй" for r in rows)
        print(f"LLM: {len(rows) - n_left}/{len(rows)} үнэлэгдсэн"
              f" ({n_err} алдаа, {n_left - n_err} хүрээгүй). Үнэлэгдээгүйг оноонд тооцоогүй.")

    report("Бүгд", rows, use_llm)
    report(f"P01–P{TEST_FROM - 1} (хөгжүүлэлт)", [r for r in rows if r["олонлог"] == "хөгжүүлэлт"], use_llm)
    report(f"P{TEST_FROM}–P30 (ЭЦСИЙН ШАЛГАЛТ)", [r for r in rows if r["олонлог"] == "шалгалт"], use_llm)


if __name__ == "__main__":
    main()
