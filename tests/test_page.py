"""Хуудасны бүтэц: хураагдсан хэсэг ч PDF-д бүтэн, анхааруулга үргэлж ил байх ёстой."""
import re

import config

PAGE = (config.PUBLIC_DIR / "index.html").read_text(encoding="utf-8")
CSS = (config.PUBLIC_DIR / "style.css").read_text(encoding="utf-8")


def block(tag_id: str, tag: str) -> str:
    return re.search(rf'<{tag}[^>]*id="{tag_id}".*?</{tag}>', PAGE, re.S).group(0)


def test_warnings_are_never_inside_a_collapsed_part():
    before = PAGE[:PAGE.index('id="warnings"')]
    assert before.count("<details") == before.count("</details>")
    doc = block("doc", "article")
    assert "<details" not in doc and "Сургалтын жишээ, хөрөнгө оруулалтын зөвлөгөө биш" in doc.split('id="doc-body"')[1].split("</div>\n        <p", 1)[1]


def test_collapsed_document_is_hidden_only_on_screen():
    assert re.search(r"@media screen \{[^}]*\.doc-body\.collapsed \{ display: none", CSS)
    assert 'id="doc-warnings"' in block("doc", "article")


def test_duplicate_table_removed_and_chat_link_added():
    assert 'id="ips-doc"' not in PAGE
    assert 'href="#chat"' in PAGE and 'id="chat"' in PAGE
    assert 'href="/#chat"' in (config.PUBLIC_DIR / "results.html").read_text(encoding="utf-8")


# ---------- 3 алхамт маягт ----------
JS = (config.PUBLIC_DIR / "app.js").read_text(encoding="utf-8")


def test_form_has_three_steps_with_the_right_fields():
    parts = re.split(r'<section class="step" data-step="\d"', PAGE)
    assert len(parts) == 4
    for part, ids in zip(parts[1:], (["goal-text", "f-goal", "f-years", "f-monthly"], ["f-age", "f-income", "f-assets", "f-baddebt"], ['name="drop"', 'name="exp"', 'name="ban"'])):
        assert all(i in part for i in ids)
    order = [parts[1].index(x) for x in ('name="kind"', 'id="f-goal"', 'id="f-years"', 'id="f-initial"', 'id="goal-text"')]
    assert order == sorted(order) and "Юунд зориулж хуримтлуулах вэ?" in parts[1]
    assert "<details" not in PAGE[PAGE.index('id="ips-form"'):PAGE.index("</form>")]
    assert "Бөглөсөн мэдээлэл" not in PAGE and 'class="stepper"' in PAGE


def test_enter_cannot_submit_the_form():
    form = PAGE[PAGE.index('<form id="ips-form"'):PAGE.index("</form>")]
    assert 'type="submit"' not in form and all('type="button"' in b for b in re.findall(r"<button[^>]*>", form))


def test_field_errors_are_in_mongolian():
    assert "validationMessage" not in JS


def test_goal_cards_are_optional_radios_with_icons():
    cards = re.findall(r'<label class="goal-card">.*?</label>', PAGE, re.S)
    assert [re.search(r'value="([^"]+)"', c).group(1) for c in cards] == ["Байр авах", "Сургалтын төлбөр", "Хөрөнгө өсгөх", "Тэтгэвэр"]
    assert all('type="radio"' in c and "<svg" in c and "checked" not in c and "required" not in c for c in cards)
    assert 'id="edit-btn"' in PAGE[PAGE.index('id="result-section"'):]


def test_main_fields_start_empty_and_no_blanks_are_inserted():
    for i in ("f-goal", "f-years"):
        tag = re.search(rf'<input id="{i}"[^>]*>', PAGE).group(0)
        assert "placeholder=" in tag and "value=" not in tag
    assert "data-starter" not in PAGE and "BLANK" not in JS


def test_hero_example_is_labelled():
    hero = PAGE[PAGE.index("hero-home"):PAGE.index('id="input-section"')]
    assert "Жишээ" in hero and "Тэнцвэртэй профайл" in hero and "7 жилийн дараа" in hero


def test_no_browser_storage_or_url_for_user_values():
    for f in ("app.js", "results.js"):
        js = (config.PUBLIC_DIR / f).read_text(encoding="utf-8")
        assert not re.search(r"localStorage|sessionStorage|indexedDB|document\.cookie|pushState|replaceState|location\.(hash|search|href)\s*=|URLSearchParams", js)


# ---------- Үе шат 3C ----------
def test_donut_colours():
    want = {"Төгрөгийн хадгаламж": "#1F4E79", "Долларын хадгаламж": "#6FA3C8", "Засгийн газрын бонд": "#0F766E",
            "Компанийн бонд": "#6BB5A6", "МХБ ТОП-20": "#C65D3B", "Гадаад индексийн ETF": "#E59A6F", "Алт": "#D9A441"}
    assert all(f'"{k}": "{v}"' in JS for k, v in want.items())


def test_goal_path_uses_the_judged_target_and_has_no_axis():
    fn = JS[JS.index("function renderGoalPath("):JS.index("// ---------- «Хэрэв … бол»")]
    assert "g.тооцсон_дүн" in fn and "axis" not in fn
    assert 'id="goal-path"' in PAGE and "өгөөжийн таамаг биш" in PAGE


# ---------- Бараан маягт ----------
def _contrast(a: str, b: str) -> float:
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, bl = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * r + .7152 * g + .0722 * bl
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def test_dark_form_colours_are_readable():
    v = dict(re.findall(r"--(form-[a-z]+): (#[0-9A-F]{6});", CSS))
    assert v == {"form-bg": "#13283F", "form-field": "#1B3652", "form-line": "#7F98B2", "form-text": "#F1F5F9", "form-muted": "#B8C7D9",
                 "form-hint": "#A9BACD", "form-active": "#5EEAD4", "form-error": "#FECACA", "form-sun": "#F6BE79", "form-ink": "#1B2A4A"}
    for bg in (v["form-bg"], v["form-field"]):
        assert all(_contrast(v[k], bg) >= 4.5 for k in ("form-text", "form-muted", "form-hint", "form-active", "form-error"))
        assert _contrast(v["form-line"], bg) >= 3 and _contrast(v["form-sun"], bg) >= 3
    assert _contrast(v["form-ink"], v["form-sun"]) >= 4.5


def test_form_melts_into_the_page():
    assert "backdrop-filter" not in CSS and 'class="card form-card"' not in PAGE
    assert 'class="hills"' in PAGE[PAGE.index('id="input-section"'):PAGE.index('id="result-section"')]


# ---------- 3C: дизайны суурь ----------
SCREEN = CSS[:CSS.index("@media print")]
RESULTS_PAGE = (config.PUBLIC_DIR / "results.html").read_text(encoding="utf-8")


def test_type_and_space_scale():
    v = dict(re.findall(r"--((?:fs|sp)-\d): (\d+)px;", CSS))
    assert v == {"fs-1": "14", "fs-2": "16", "fs-3": "20", "fs-4": "28", "fs-5": "48", "sp-1": "8", "sp-2": "16", "sp-3": "24", "sp-4": "40", "sp-5": "64"}


def test_screen_sizes_use_the_scale():
    # Үл хамаарах зүйл: нүүрний h1 (clamp), donut доторх SVG нэгж, профайлын нэр (утсанд багтаана)
    sizes = [s.strip() for s in re.findall(r"font-size:([^;}]+)", SCREEN)]
    odd = [s for s in sizes if not re.fullmatch(r"var\(--fs-\d\)", s)]
    assert sorted(odd) == sorted(["clamp(38px, 6.2vw, 68px)", "11px", "22px", "min(var(--fs-5), 10vw)"])
    gaps = re.findall(r"(?:^|[ {;])(?:margin|padding|gap)(?:-\w+)?:([^;}]+)", SCREEN)
    assert not [g for g in gaps if any(int(n) > 4 for n in re.findall(r"(\d+)px", g))]


def test_no_selector_is_defined_twice():
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    top, depth, start = [], 0, 0
    for i, ch in enumerate(css):
        if ch == "{":
            if depth == 0:
                top.append(css[start:i].strip())
            depth += 1
        elif ch == "}":
            depth -= 1
            start = i + 1 if depth == 0 else start
    assert len(top) == len(set(top)), sorted({s for s in top if top.count(s) > 1})


def test_boxes_only_on_form_document_and_warnings():
    assert [c for c in re.findall(r'class="([^"]*)"', PAGE) if "card" in c.split()] == ["card doc"]


def test_motion_is_short_and_can_be_turned_off():
    assert all(float(s) <= .5 for s in re.findall(r"animation:[^;]*?(\d*\.?\d+)s", CSS)) and "@keyframes donut-draw" in CSS and "@keyframes path-draw" in CSS
    calm = CSS[CSS.index("@media (prefers-reduced-motion: reduce)"):]
    assert "animation: none !important" in calm and "transition: none !important" in calm
    assert 'behavior: "smooth"' not in JS  # гүйлгэхдээ ч хэрэглэгчийн тохиргоог дагана


def test_money_fields_are_text_with_commas():
    money = re.findall(r'<input[^>]*class="money"[^>]*>', PAGE)
    assert len(money) == 8
    assert all('type="text"' in m and 'inputmode="numeric"' in m and 'pattern="[0-9,]*"' in m for m in money)


def test_light_page_colours_are_readable():
    v = dict(re.findall(r"--([a-z-]+): (#[0-9A-Fa-f]{6});", CSS[:CSS.index("}")]))
    for bg in ("#FFFFFF", v["page-light"], v["bg"]):
        assert all(_contrast(v[k], bg) >= 4.5 for k in ("navy", "teal", "text", "muted", "error", "ok", "caution"))
    assert "#94A3B8" not in SCREEN


def test_buttons_are_at_least_44px():
    assert all(int(h) >= 44 for h in re.findall(r"\.btn[\w-]*[^{}]*\{[^}]*?(?<![-\w])height: (\d+)px", CSS))


def test_pages_share_the_same_style_version():
    assert re.search(r"style\.css\?v=(\d+)", PAGE).group(1) == re.search(r"style\.css\?v=(\d+)", RESULTS_PAGE).group(1)


# ---------- Брэнд ----------
def test_brand_name_and_tagline():
    server = (config.PUBLIC_DIR.parent / "server.py").read_text(encoding="utf-8")
    readme = (config.PUBLIC_DIR.parent / "README.md").read_text(encoding="utf-8")
    assert '<h1 lang="en">Build Your Financial Future.</h1>' in PAGE and "<title>STRATIVA</title>" in PAGE
    assert "STRATIVA-гийн гурван хэсэг" in RESULTS_PAGE and "<title>Загварын үр дүн — STRATIVA</title>" in RESULTS_PAGE
    for page in (PAGE, RESULTS_PAGE):
        assert 'aria-label="STRATIVA — нүүр"><span class="logo-word">STRATIVA</span></a>' in re.sub(r">\s+<", "><", page)
        assert "%3ES%3C/text%3E" in page  # favicon
    assert 'FastAPI(title="STRATIVA")' in server and readme.startswith("# STRATIVA\n\n> Build Your Financial Future.")
    for text in (PAGE, RESULTS_PAGE, JS, CSS, server, readme):
        assert not re.search(r"IPS туслах|Мөнгөө зорилготойгоо холбо", text, re.I)
    assert re.search(r"\.logo-word \{[^}]*font-weight: 700; letter-spacing: \.08em", CSS)
    assert "IPS гаргах" in PAGE  # баримтын нэр хэвээр


# ---------- Нэртэй алхам, шилжилт ----------
def test_stepper_names_and_marks_the_current_step():
    stepper = re.search(r'<ol class="stepper".*?</ol>', PAGE, re.S).group(0)
    assert re.findall(r"<b>(\d)</b><span>([^<]+)</span>", stepper) == [("1", "Зорилго"), ("2", "Санхүү"), ("3", "Эрсдэл")]
    assert stepper.count('aria-current="step"') == 1 and stepper.count("disabled") == 2 and stepper.count('type="button"') == 3
    assert "Мэдээлэл бүрэн" not in JS and "step-filled" not in PAGE + JS


def test_step_buttons_say_where_they_lead():
    assert 'id="next-btn" type="button">Үргэлжлүүлэх: Санхүү →</button>' in PAGE and "Үргэлжлүүлэх: Эрсдэл →" in JS
    actions = PAGE[PAGE.index('class="actions"'):PAGE.index('id="ask-box"')]
    order = [actions.index(f'id="{i}"') for i in ("back-btn", "next-btn", "submit-btn", "reset-btn")]
    assert order == sorted(order) and 'class="btn btn-link" id="submit-btn"' in actions


def test_step_motion_follows_the_brief():
    fn = JS[JS.index("function goStep("):JS.index("function nextStep(")]
    assert "duration: 120" in fn and "duration: 260" in fn and "ease-out" in fn and "24 *" in fn and "calm.matches" in fn


def test_small_form_fixes():
    assert "Нийт хадгаламж" not in PAGE and "Хадгаламж, бэлэн мөнгө (₮)" in PAGE
    assert "ML эрсдэлийн оноог" not in PAGE and "Нөөц сан, эрсдэл даах чадварыг тооцоход хэрэглэнэ." in PAGE
    header, footer = PAGE[PAGE.index("<header"):PAGE.index("</header>")], PAGE[PAGE.index("<footer"):]
    assert "results.html" not in header and re.search(r'href="/results\.html"[^>]*>AI-г хэрхэн шалгасан бэ\?</a>', footer)
    assert re.search(r'<h2 id="profile-title" tabindex="-1">Таны профайл</h2>', PAGE)
