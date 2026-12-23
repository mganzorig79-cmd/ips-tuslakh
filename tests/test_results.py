"""/results: файл байхгүй бол тоо зохиохгүй (null), байвал run_eval-тэй ижил тоо."""
import csv

from fastapi.testclient import TestClient

import config
import results
import server

client = TestClient(server.app)


def test_missing_files_give_null(tmp_path, monkeypatch):
    monkeypatch.setattr(results, "EVAL", tmp_path)              # хоосон eval хавтас
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)           # ml_results.json ч алга
    d = client.get("/results").json()
    assert d == {"ml": None, "llm": None, "rag": None}


def test_llm_and_rag_metrics_from_files(tmp_path, monkeypatch):
    monkeypatch.setattr(results, "EVAL", tmp_path)
    (tmp_path / "results.csv").write_text(
        "ID,олонлог,зөв_профайл,зөв_зөрчил,baseline_профайл,baseline_зөрчил,llm_профайл,llm_зөрчил,llm_төлөв,llm_алдаа\n"
        "P01,хөгжүүлэлт,Хамгаалалттай,True,Хамгаалалттай,False,Хамгаалалттай,True,үнэлэгдсэн,\n"
        "P02,хөгжүүлэлт,Өсөлтийн,False,Тэнцвэртэй,False,Өсөлтийн,False,кэш,\n"
        "P21,шалгалт,Тэнцвэртэй,False,Тэнцвэртэй,False,,False,үнэлэгдээгүй,429\n", encoding="utf-8-sig")
    (tmp_path / "rag_results.csv").write_text(
        "асуулт,эх_сурвалж_файл,хайлт_зөв,иш_зөв,сөрөг_зөв,төлөв\n"
        "a,x.pdf,True,True,,хариулсан\nb,y.pdf,True,False,,кэш\nc,ОЛДОХГҮЙ,,,True,хариулсан\nd,z.pdf,,,,хариулаагүй\n",
        encoding="utf-8-sig")
    d = client.get("/results").json()
    llm = d["llm"]
    assert llm["llm_үнэлэгдсэн"] == 2 and llm["llm_үнэлэгдээгүй"] == 1
    all_ = llm["хэсгүүд"][0]
    assert all_["llm"]["n"] == 2 and all_["llm"]["accuracy"] == 1.0   # үнэлэгдээгүйг тооцоогүй
    assert all_["baseline"]["n"] == 3 and round(all_["baseline"]["accuracy"], 3) == 0.667
    assert llm["хэсгүүд"][2]["llm"] is None                           # P21 үнэлэгдээгүй
    rag = d["rag"]
    assert rag["хариулсан"] == 3 and rag["хариулаагүй"] == 1
    assert rag["хайлт_зөв"] == {"зөв": 2, "нийт": 2, "хувь": 1.0}
    assert rag["иш_зөв"] == {"зөв": 1, "нийт": 2, "хувь": 0.5}
    assert rag["сөрөг_зөв"] == {"зөв": 1, "нийт": 1, "хувь": 1.0}


# ---------- Demo Day, үе шат 2 ----------
def test_conflict_precision_from_real_file():
    """Байгаа eval/results.csv: LLM нийт 8/9, эцсийн шалгалт 2/3."""
    parts = results.llm_eval()["хэсгүүд"]
    everyone, final = parts[0]["llm"], parts[2]["llm"]
    assert (everyone["зөв_зөрчил"], everyone["таасан_зөрчил"], everyone["precision"]) == (8, 9, 0.889)
    assert (final["зөв_зөрчил"], final["таасан_зөрчил"], final["precision"]) == (2, 3, 0.667)


def test_precision_is_null_when_nothing_flagged():
    row = {"зөв_профайл": "Өсөлтийн", "baseline_профайл": "Өсөлтийн", "зөв_зөрчил": True, "baseline_зөрчил": False}
    assert results._clean(results.metrics([row], "baseline"))["precision"] is None


def _rows(name):
    with open(config.BASE_DIR / "eval" / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_manual_sheet_matches_rag_results():
    """Гараар дүгнэх хүснэгт бодит хариултуудтай ижил. «дүгнэлт»-ийг хүн бөглөнө, тест шалгахгүй."""
    manual, real = _rows("rag_manual.csv"), _rows("rag_results.csv")
    assert list(manual[0]) == ["асуулт", "хариулт", "эх_сурвалж", "дүгнэлт", "тайлбар"]
    assert [(m["асуулт"], m["эх_сурвалж"]) for m in manual] == [(r["асуулт"], r["эх_сурвалж"]) for r in real]
    assert all(m["хариулт"] and r["хариулт"].startswith(m["хариулт"]) for m, r in zip(manual, real))


def test_page_texts_are_honest():
    js = (config.PUBLIC_DIR / "results.js").read_text(encoding="utf-8")
    assert "хариултын зөв байдал биш" in js and "Хариулт зөв файлаас" not in js
    page = (config.PUBLIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "Туршилтын үзүүлэлт" in page and 'id="step-filled"' in page and "IPS-ийн нарийвчлал" not in page
    acc = {m["нэр"]: m["accuracy"] for m in results.ml()["загварууд"]}
    assert str(acc["Random Forest"]) in page and str(acc["Baseline"]) in page  # карт дээрх тоо файлтай ижил


def test_confusion_matrix_from_real_file():
    m = results.llm_eval()["матриц"]
    assert m["ангилал"] == ["Хамгаалалттай", "Тэнцвэртэй", "Өсөлтийн"]
    llm, kw = m["llm"], m["baseline"]
    assert llm["тоо"] == [[16, 0, 0], [1, 8, 0], [0, 0, 5]]       # мөр = зөв, багана = таасан
    assert (llm["n"], llm["эрсдэлтэй_тал"], llm["болгоомжтой_тал"]) == (30, 0, 1)
    assert (kw["n"], kw["эрсдэлтэй_тал"], kw["болгоомжтой_тал"]) == (30, 10, 3)
    assert (llm["эрсдэлтэй_хувь"], kw["эрсдэлтэй_хувь"]) == (0.0, 33.3)


def test_matrix_skips_unevaluated_rows():
    rows = [{"зөв_профайл": "Хамгаалалттай", "llm_профайл": "Өсөлтийн", "llm_төлөв": "кэш"},
            {"зөв_профайл": "Хамгаалалттай", "llm_профайл": "", "llm_төлөв": "үнэлэгдээгүй"}]
    m = results.confusion(rows, "llm")
    assert m["n"] == 1 and m["эрсдэлтэй_тал"] == 1
    assert results.confusion(rows[1:], "llm") is None


def test_date_is_when_the_evaluation_ran_not_when_the_file_was_copied(tmp_path, monkeypatch):
    # Render файлыг хуулахад файлын цаг өөрчлөгдөнө: огноог eval/dates.json-оос л авна
    import json
    import os
    import run_eval
    for name in ("results.csv", "rag_results.csv"):
        (tmp_path / name).write_bytes((results.EVAL / name).read_bytes())
        os.utime(tmp_path / name, (0, 0))
    monkeypatch.setattr(results, "EVAL", tmp_path)
    d = client.get("/results").json()
    assert d["llm"]["огноо"] is None and d["rag"]["огноо"] is None        # мэдэхгүй бол огноо зохиохгүй
    (tmp_path / "dates.json").write_text(json.dumps({"results.csv": "2026-12-22 19:50"}), encoding="utf-8")
    d = client.get("/results").json()
    assert d["llm"]["огноо"] == "2026-12-22 19:50" and d["rag"]["огноо"] is None
    run_eval.save_date(tmp_path / "rag_results.csv")                      # үнэлгээ дуусахад огноо нэмэгдэнэ
    d = client.get("/results").json()
    assert d["llm"]["огноо"] == "2026-12-22 19:50" and d["rag"]["огноо"].startswith("20")


def test_saved_dates_of_the_current_results():
    d = client.get("/results").json()
    assert d["llm"]["огноо"] and d["rag"]["огноо"]
    for f in ("run_eval.py", "rag_eval.py"):
        assert "save_date(a.out)" in (results.EVAL / f).read_text(encoding="utf-8")
