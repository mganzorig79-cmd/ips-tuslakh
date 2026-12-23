"""eval/rag_questions.csv дахь асуултуудад /ask-ийн аргаар хариулт гаргаж CSV-д хадгална.

Ажиллуулах (төслийн хавтаснаас):  .venv/bin/python eval/rag_eval.py
Амжилттай хариу eval/rag_cache.json-д хадгалагдаж, дахин ажиллуулахад API дуудахгүй.
"""
import argparse
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
import rag  # noqa: E402
from run_eval import is_quota_error, quota_summary, save_date  # noqa: E402  (ижил дүрмээр 429 танина)

CACHE_PATH = ROOT / "eval" / "rag_cache.json"
EXPECTED_COL = "эх_сурвалж_файл"   # байвал хайлт/иш татлагыг шалгана


def judge(expected: str, res: dict) -> dict:
    """Зөв файл хайлтад орсон уу, түүнээс иш татсан уу, сөрөг тест зөв үү."""
    expected = (expected or "").strip()
    if not expected:
        return {}
    if not expected.lower().endswith(".pdf"):  # сөрөг тест: олдох ёсгүй
        return {"сөрөг_зөв": not res["олдсон"]}
    hit = expected in [h.get("файл", h["эх"].split(",")[0]) for h in res["хайлтын_хэсгүүд"]]
    cited = expected in res.get("иш_татсан_файл", [s.split(",")[0] for s in res["эх_сурвалж"]])
    return {"хайлт_зөв": hit, "иш_зөв": cited}


def question_col(cols: list[str]) -> str:
    for c in cols:
        if "асуулт" in c.lower() or "question" in c.lower():
            return c
    sys.exit(f"Асуултын багана олдсонгүй ('асуулт' эсвэл 'question' нэртэй). Баганууд: {cols}")


def key(q: str, n_chunks: int) -> str:
    """Асуулт, загвар, prompt, индекс өөрчлөгдвөл кэш хүчингүй."""
    raw = "\n".join([config.GEMINI_MODEL, config.EMBED_MODEL, rag.PROMPT, str(n_chunks), q])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=ROOT / "eval" / "rag_questions.csv", type=Path)
    ap.add_argument("--out", default=ROOT / "eval" / "rag_results.csv", type=Path)
    ap.add_argument("--sleep", default=13.0, type=float, help="асуулт хоорондын хүлээлт (сек)")
    a = ap.parse_args()

    with open(a.csv, encoding="utf-8-sig", newline="") as f:
        src = list(csv.DictReader(f))
    if not src:
        sys.exit("Асуултын файл хоосон байна.")
    qcol = question_col(list(src[0]))
    n_chunks = rag.collection().count()
    if not n_chunks:
        sys.exit("Индекс хоосон. Эхлээд build_index.py-г ажиллуулна уу.")

    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}
    rows, called, stop_msg = [], 0, ""
    for i, r in enumerate(src, 1):
        row = dict(r) | {"хариулт": "", "олдсон": "", "эх_сурвалж": "", "хайлтын_хэсгүүд": "",
                         "хайлт_зөв": "", "иш_зөв": "", "сөрөг_зөв": "",
                         "төлөв": "хариулаагүй", "алдаа": ""}
        rows.append(row)
        q = r[qcol].strip()
        k = key(q, n_chunks)
        if k in cache:  # зогссон ч кэштэйг харуулна (API дуудахгүй)
            res, row["төлөв"] = cache[k], "кэш"
        elif stop_msg:
            continue
        else:
            if called:
                time.sleep(a.sleep)
            called += 1
            try:
                res = rag.ask(q, attempts=1)
            except KeyboardInterrupt:
                stop_msg = "гараар зогсоосон (Ctrl+C)"
                continue
            except Exception as e:
                if is_quota_error(e):
                    stop_msg = str(e)
                    continue
                row["алдаа"] = f"{type(e).__name__}: {e}"[:300]
                print(f"[{i}] алдаа — {row['алдаа']}", flush=True)
                continue
            cache[k] = res
            CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
            row["төлөв"] = "хариулсан"
        row["хариулт"] = res["хариулт"]
        row["олдсон"] = res["олдсон"]
        row["эх_сурвалж"] = "; ".join(res["эх_сурвалж"])
        row.update(judge(r.get(EXPECTED_COL, ""), res))
        row["хайлтын_хэсгүүд"] = " | ".join(f"{h['эх']} (зай {h['зай']})" for h in res["хайлтын_хэсгүүд"])
        first = res["хариулт"].split("\n")[0]
        print(f"[{i}] {q[:60]}\n     → {first[:110]}{'…' if len(first) > 110 else ''}"
              f"{'  (кэш)' if row['төлөв'] == 'кэш' else ''}", flush=True)

    with open(a.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    save_date(a.out)

    done = [r for r in rows if r["төлөв"] in ("хариулсан", "кэш")]
    print(f"\nҮр дүн хадгалагдлаа: {a.out}")
    print(f"Хариулсан: {len(done)}/{len(rows)} · үүнээс эх сурвалжаас олдсон: "
          f"{sum(r['олдсон'] is True for r in done)}, «{rag.NOT_FOUND}»: {sum(r['олдсон'] is False for r in done)}"
          f" · алдаа: {sum(bool(r['алдаа']) for r in rows)}")
    pos = [r for r in done if r["хайлт_зөв"] != ""]
    neg = [r for r in done if r["сөрөг_зөв"] != ""]
    if pos or neg:
        print("\n=== Оноо (зөвхөн хариулсан асуултууд дээр) ===")
    if pos:
        print(f"Хайлт зөв файлыг олсон (4 хэсгийн дотор): {sum(r['хайлт_зөв'] for r in pos)}/{len(pos)}")
        print(f"Хариулт зөв файлаас иш татсан:             {sum(r['иш_зөв'] for r in pos)}/{len(pos)}")
    if neg:
        print(f"Сөрөг тест («{rag.NOT_FOUND}» гэх ёстой):   {sum(r['сөрөг_зөв'] for r in neg)}/{len(neg)}")
    if stop_msg:
        print("\n⛔ " + ("Зогслоо: " + stop_msg if "гараар" in stop_msg
                        else quota_summary(stop_msg) + ". Дахин оролдохгүйгээр зогслоо."))
        print("   Дахин ажиллуулахад кэштэй асуултуудыг алгасаад үргэлжилнэ.")


if __name__ == "__main__":
    main()
