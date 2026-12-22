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
    assert parts[1].index('id="goal-text"') < parts[1].index('id="f-goal"')
    assert "<details" not in PAGE[PAGE.index('id="ips-form"'):PAGE.index("</form>")]
    assert "Бөглөсөн мэдээлэл" not in PAGE and 'id="step-bar"' in PAGE


def test_enter_cannot_submit_the_form():
    form = PAGE[PAGE.index('<form id="ips-form"'):PAGE.index("</form>")]
    assert 'type="submit"' not in form and all('type="button"' in b for b in re.findall(r"<button[^>]*>", form))


def test_field_errors_are_in_mongolian():
    assert "validationMessage" not in JS


def test_starters_and_edit_button_exist():
    assert re.findall(r'data-starter="[^"]+">([^<]+)<', PAGE) == ["Байр авах", "Сургалтын төлбөр", "Тэтгэвэр", "Хөрөнгө өсгөх"]
    assert 'id="edit-btn"' in PAGE[PAGE.index('id="result-section"'):]


def test_hero_example_is_labelled():
    hero = PAGE[PAGE.index("hero-home"):PAGE.index('id="input-section"')]
    assert "Жишээ" in hero and "Тэнцвэртэй профайл" in hero and "7 жилийн дараа" in hero


def test_no_browser_storage_or_url_for_user_values():
    for f in ("app.js", "results.js"):
        js = (config.PUBLIC_DIR / f).read_text(encoding="utf-8")
        assert not re.search(r"localStorage|sessionStorage|indexedDB|document\.cookie|pushState|replaceState|location\.(hash|search|href)\s*=|URLSearchParams", js)
