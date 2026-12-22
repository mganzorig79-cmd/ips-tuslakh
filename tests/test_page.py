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
