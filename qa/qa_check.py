"""STRATIVA — QA шалгалт (хөтөч + API).

Ажиллуулах:
    .venv/bin/pip install -r requirements-dev.txt        # playwright
    .venv/bin/python qa/qa_check.py                      # http://localhost:3000
    .venv/bin/python qa/qa_check.py https://<нэр>.onrender.com

Системийн Google Chrome-ыг headless горимоор ашиглана (тусдаа браузер татахгүй).
Screenshot-ууд qa/shots/ хавтсанд хадгалагдана.
"""
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000").rstrip("/")
SHOTS = Path(__file__).resolve().parent / "shots"
SHOTS.mkdir(exist_ok=True)
results = []  # (хэсэг, нэр, давсан эсэх, тэмдэглэл)


def check(section, name, ok, note=""):
    results.append((section, name, bool(ok), note))
    print(f"  {'✅' if ok else '❌'} {name}{(' — ' + note) if note else ''}", flush=True)


def api(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


health = api("/api/health")[1]
DEMO = health.get("demo_mode")
print(f"Сервер: {BASE} · demo_mode={DEMO}\n")
EXPECTED = {"tentsvertei": ("Тэнцвэртэй", False), "osoltiin": ("Өсөлтийн", False), "zorchiltei": ("Хамгаалалттай", True)}
examples = api("/api/examples")[1]

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    console_errors = []  # бүх хуудасны console алдаа

    def watch(page):
        page.errors = []
        page.on("console", lambda m: m.type == "error" and (page.errors.append(m.text), console_errors.append(m.text)))
        page.on("pageerror", lambda e: (page.errors.append(str(e)), console_errors.append(str(e))))
        page.on("dialog", lambda d: (page.errors.append(f"DIALOG: {d.message}"), d.dismiss()))
        return page

    def new_page(width=1280, height=900):
        page = watch(browser.new_context(viewport={"width": width, "height": height}).new_page())
        page.goto(BASE + "/")
        page.wait_for_load_state("networkidle")
        return page

    def submit(page):
        page.click("#submit-btn")
        # Өмнөх үр дүн дэлгэц дээр үлддэг тул товч дахин идэвхжтэл (шинэ хариу иртэл) хүлээнэ
        page.wait_for_selector("#submit-btn:not([disabled])", timeout=120000)
        page.wait_for_selector("#result-section:not([hidden])", timeout=5000)
        page.wait_for_timeout(1000)

    # ---------- 1. 3 жишээ профайл ----------
    print("1. Жишээ профайлууд")
    page = new_page()
    for i, ex in enumerate(examples, 1):
        page.click("#example-btn")
        submit(page)
        badge = page.inner_text("#profile-badge")
        warns = page.locator("#warnings .warning").count()
        ips_rows = page.locator("#ips-doc > div").count()
        ips_empty = page.evaluate("[...document.querySelectorAll('#ips-doc dd')].some(d => !d.innerText.trim())")
        legend = page.evaluate("[...document.querySelectorAll('#alloc-legend .pct')].map(e => parseInt(e.innerText))")
        chart_ok = page.evaluate("document.querySelectorAll('#alloc-chart circle').length === document.querySelectorAll('#alloc-legend li').length")
        ml = page.inner_text("#ml-body")
        tag = ex["нэр"]
        if DEMO and ex["id"] in EXPECTED:
            exp_p, exp_c = EXPECTED[ex["id"]]
            check(1, f"{tag}: профайл = {exp_p}", badge == exp_p, f"гарсан: {badge}")
            check(1, f"{tag}: зөрчлийн анхааруулга {'байх' if exp_c else 'байхгүй'}", (warns > 0) == exp_c, f"{warns} анхааруулга")
        else:
            check(1, f"{tag}: профайл гарсан", badge in {"Хамгаалалттай", "Тэнцвэртэй", "Өсөлтийн"}, badge)
        check(1, f"{tag}: IPS 6 мөр бүгд бөглөгдсөн", ips_rows == 6 and not ips_empty, f"{ips_rows} мөр")
        check(1, f"{tag}: donut chart зурагдсан, нийлбэр 100%", chart_ok and sum(legend) == 100, f"{legend}")
        secs = page.locator("#sec-list .sec").count()
        check(1, f"{tag}: үнэт цаасны төрөл, 8 бүлэгтэй дэлгэрэнгүй IPS", secs >= 10 and page.locator("#ips-full section").count() == 8, f"{secs} хэрэгсэл")
        check(1, f"{tag}: ML оноо гарсан", "магадлал" in ml, ml.split("\n")[0][:40])
        page.screenshot(path=str(SHOTS / f"1_example_{i}.png"), full_page=True)

    # ---------- 2. Оролтын хязгаар, хувийн мэдээлэл, XSS ----------
    print("\n2. Оролт")
    page = new_page()
    page.fill("#goal-text", "   ")
    page.click("#submit-btn")
    page.wait_for_timeout(300)
    err = page.inner_text("#form-error") if page.locator("#form-error").is_visible() else ""
    check(2, "UI: хоосон текстэд алдааны мессеж", "бичнэ үү" in err, err)
    code, d = api("/analyze", {"text": "  "})
    check(2, "API: хоосон текст → 400 + монгол мессеж", code == 400 and "хоосон" in d.get("detail", ""), f"{code}")
    page.fill("#goal-text", "а" * 2500)
    n = page.evaluate("document.getElementById('goal-text').value.length")
    check(2, "UI: textarea 2000 тэмдэгтээр тасардаг", n == 2000, f"{n} тэмдэгт, тоолуур {page.inner_text('#goal-count')}")
    code, d = api("/analyze", {"text": "а" * 2001})
    check(2, "API: 2001 тэмдэгт → 413 + монгол мессеж", code == 413 and "2000" in d.get("detail", ""), f"{code}")
    code, d = api("/ask", {"question": "а" * 2001})
    check(2, "API /ask: 2001 тэмдэгт → 413", code == 413, f"{code}")
    pii_text = "2 жилийн дараа машин авна. Мөнгөө алдахаас айдаг. Утас 99112233, имэйл bat@gmail.com, регистр УБ90010112."
    code, d = api("/analyze", {"text": pii_text})
    dump = json.dumps(d, ensure_ascii=False)
    leaked = [s for s in ["99112233", "bat@gmail.com", "90010112"] if s in dump]
    check(2, "Утас/имэйл/регистр нуугдсан (хариунд гарахгүй)", code == 200 and d.get("нуусан_мэдээлэл") == 3 and not leaked,
          f"нуусан={d.get('нуусан_мэдээлэл')}, хариунд үлдсэн={leaked or 'алга'}")
    xss = '<img src=x onerror="alert(1)"> 3 жилийн дараа байр авна'
    page.fill("#goal-text", xss)
    submit(page)
    check(2, "XSS: HTML код ажиллахгүй, текст хэвээр", not any("DIALOG" in e for e in page.errors)
          and page.locator("#ips-doc img").count() == 0)

    # ---------- 3. ML guard ----------
    print("\n3. ML guard")
    page = new_page()
    page.click("#example-btn")
    page.fill("#f-income", "0")
    submit(page)
    gray = page.evaluate("document.getElementById('ml-body').classList.contains('ml-gray')")
    txt = page.inner_text("#ml-body")
    check(3, "UI: орлого 0 → ML оноо саарал + анхааруулга", gray and "найдвартай биш" in txt)
    body = {"нас": 30, "сарын_орлого": 0, "нийт_өр": 0, "нөөц_мөнгө": 1000000, "цэвэр_хөрөнгө": 1000000,
            "байртай": False, "хүүхдийн_тоо": 0, "гэрлэсэн": False, "боловсрол": "Бүрэн дунд"}
    code, d = api("/risk-score", body)
    check(3, "API: out_of_range=true + тайлбар", d.get("out_of_range") is True and "найдвартай биш" in d.get("тайлбар", ""))
    code, d = api("/risk-score", {**body, "сарын_орлого": 2000000})
    check(3, "API: хэвийн орлого → out_of_range=false", d.get("out_of_range") is False)
    page.screenshot(path=str(SHOTS / "3_ml_guard.png"), full_page=True)

    # ---------- 4. /ask ----------
    print("\n4. Чат (/ask)")
    page = new_page()

    def ask(q):
        before = page.locator(".msg-bot:not(.loading)").count()
        page.fill("#chat-input", q)
        page.click("#chat-btn")
        page.wait_for_function(f"document.querySelectorAll('.msg-bot:not(.loading)').length > {before}", timeout=120000)
        return page.locator(".msg-bot:not(.loading)").last

    m = ask("Хадгаламжийн даатгал хэдэн төгрөг хүртэл вэ?")
    srcs = m.locator(".sources li").all_inner_texts()
    text = m.inner_text()
    check(4, "Даатгал: эх сурвалж (файл, хуудас) харагдсан", any(re.search(r"\.pdf, х\. \d", s) for s in srcs), "; ".join(srcs)[:120])
    check(4, "Даатгал: даатгалын хуулиас олсон", any("hadgalamjiin_daatgal_huuli.pdf" in s for s in srcs))
    check(4, "Даатгал: «20 сая» гэсэн хариулт", "20 сая" in text)
    m = ask("Хамгийн сайн пицца хаана байдаг вэ?")  # оноо 0.56 < босго 0.65 → LLM дуудахгүй
    check(4, "Сэдэвгүй асуулт: босгоор «Мэдээлэл олдсонгүй»", "Мэдээлэл олдсонгүй" in m.inner_text() and m.locator(".sources").count() == 0)
    m = ask("Биткойны үнэ хэд вэ?")
    btc_ok = "Мэдээлэл олдсонгүй" in m.inner_text() and m.locator(".sources").count() == 0
    if DEMO:
        # Оноо 0.666 > босго 0.65 тул demo-д таслагдахгүй (LLM-гүй). Бодит горимд prompt дүрэм таслана.
        print(f"  ⚠️  Биткойн (demo): {'олдсонгүй' if btc_ok else 'хэсэг харуулсан'} — мэдэгдэж буй хязгаарлалт, тоонд оруулаагүй")
    else:
        check(4, "Биткойн: «Мэдээлэл олдсонгүй»", btc_ok)
    page.locator("#chat-log").screenshot(path=str(SHOTS / "4_chat.png"))

    # ---------- 5. /results ----------
    print("\n5. /results хуудас")
    data = api("/results")[1]
    page = new_page()
    page.click("text=AI-г хэрхэн шалгасан бэ?")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)
    whole = page.inner_text("main")
    if data["ml"]:
        nums = [f"{m['accuracy']:.3f}" for m in data["ml"]["загварууд"]] + [f"{m['macro_f1']:.3f}" for m in data["ml"]["загварууд"]]
        table = page.evaluate("[...document.querySelectorAll('.table-view td')].map(t => t.textContent)")
        check(5, "ML: 6 тоо JSON-той таарч байна", all(x in table for x in nums), " ".join(nums))
        charts = page.evaluate("[...document.querySelectorAll('.mini canvas')].filter(c => Chart.getChart(c)).length")
        check(5, "ML: 2 график зурагдсан", charts == 2)
    for key, label in [("llm", "LLM"), ("rag", "RAG")]:
        if data[key] is None:
            check(5, f"{label}: файлгүй → «Үнэлгээ хийгдээгүй»", "Үнэлгээ хийгдээгүй" in whole)
    if data["llm"]:
        cells = page.evaluate("[...document.querySelectorAll('#llm-body td')].map(t => t.textContent)")
        exp = [f"{s['baseline'][k]:.2f}" for s in data["llm"]["хэсгүүд"] for k in ("accuracy", "macro_f1", "recall")]
        check(5, "LLM хэсэг: baseline 9 тоо JSON-той таарч байна", all(e in cells for e in exp), " ".join(exp))
        if not data["llm"]["llm_ажилласан"]:
            check(5, "LLM ажиллаагүй → «LLM-ийн үнэлгээ хийгдээгүй»", "LLM-ийн үнэлгээ хийгдээгүй" in whole)
    if data["rag"]:
        for k in ("хайлт_зөв", "иш_зөв", "сөрөг_зөв"):
            if data["rag"][k]:
                check(5, f"RAG {k} хувь харагдсан", f"{round(data['rag'][k]['хувь'] * 100)}%" in whole)

    # ---------- 6. Утас 375px ----------
    print("\n6. Утас (375px)")
    for url, name in [("/", "home"), ("/results.html", "results")]:
        page = watch(browser.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=2,
                                         is_mobile=True, has_touch=True).new_page())
        page.goto(BASE + url)
        page.wait_for_load_state("networkidle")
        if name == "home":
            page.click("#example-btn"); page.click("#example-btn"); page.click("#example-btn")
            page.click("#submit-btn")
            page.wait_for_selector("#result-section:not([hidden])")
            page.fill("#chat-input", "Хадгаламжийн даатгал хэдэн төгрөг хүртэл вэ?")
            page.click("#chat-btn")
            page.wait_for_selector(".msg-bot:not(.loading)", timeout=120000)
        page.wait_for_timeout(1200)
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        # Хүрээнээс гарсан элементүүд (хүснэгтийн гүйлгэх хайрцгийн доторхоос бусад)
        out = page.evaluate("""() => [...document.querySelectorAll('body *')].filter(e => {
            if (e.closest('.tbl-wrap')) return false;
            const r = e.getBoundingClientRect();
            return r.width > 0 && (r.right > window.innerWidth + 1 || r.left < -1);
        }).slice(0, 5).map(e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : ''))""")
        small_btn = page.evaluate("""() => [...document.querySelectorAll('button, .btn')].filter(b => {
            const r = b.getBoundingClientRect(); return r.width > 0 && r.height < 36; }).map(b => b.textContent.trim()).slice(0, 5)""")
        check(6, f"{url}: хажуу тийш гүйлгэх шаардлагагүй", overflow <= 0, f"{overflow}px илүү")
        check(6, f"{url}: дэлгэцээс гарсан элемент алга", not out, ", ".join(out))
        # Карт доторх хайрцаг картаасаа гарсан эсэх (дэлгэцэн дотор байсан ч)
        spill = page.evaluate("""() => [...document.querySelectorAll('.card > *, .card .mini, .card .tile')].filter(e => {
            const c = e.closest('.card'); if (!c || e === c) return false;
            return e.getBoundingClientRect().right > c.getBoundingClientRect().right + 1;
        }).slice(0, 5).map(e => e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : ''))""")
        check(6, f"{url}: карт доторх хайрцаг картаасаа гараагүй", not spill, ", ".join(spill))
        check(6, f"{url}: товчнууд хуруугаар дарахад хангалттай (≥36px)", not small_btn, ", ".join(small_btn))
        page.screenshot(path=str(SHOTS / f"6_mobile_{name}.png"), full_page=True)

    print("\n7. Ерөнхий")
    check(7, "Бүх хуудсанд console/JS алдаа алга", not console_errors, "; ".join(console_errors)[:200])
    browser.close()

failed = [r for r in results if not r[2]]
print(f"\nДүн: {len(results) - len(failed)}/{len(results)} давсан")
for s, n, _, note in failed:
    print(f"  ❌ [{s}] {n} — {note}")
sys.exit(1 if failed else 0)
