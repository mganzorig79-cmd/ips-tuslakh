"""Хувийн мэдээллийг LLM руу илгээхээс өмнө «[нуусан]» болгож солино.

Мөнгөн дүн ба дугаарыг ялгах дүрэм: валют/тоон үг дагавал эсвэл «дугуй» дүн бол үлдээнэ.
Эргэлзээтэй бол (утасны эхлэлтэй 99000000 гэх мэт) нууна.
"""
import re

MASK = "[нуусан]"

_CURRENCY = re.compile(r"\s*(?:₮|төг|tug|mnt|сая|мянга)", re.IGNORECASE)
# Тооны яг өмнө эдгээр үг байвал утас/дансны дугаар. «дансанд 15 сая» нь дүн тул «данс», «дансны»-ыг л авна.
_ID_BEFORE = re.compile(r"(?:утас\w*|дугаар\w*|данс(?:ны)?|iban|залга\w*|холбогд\w*)(?:\s+(?:нь|минь|маань))?[\s:№#-]*$", re.IGNORECASE)
_MONEY_BEFORE = re.compile(
    r"(?:хадгаламж|хуримтлал|орлого|цалин|зарлага|зээл|өр|хөрөнгө|мөнгө|дүн|төлбөр|үнэ)\w*(?:\s+(?:нь|минь|маань))?[\s:]*$", re.IGNORECASE)


def _is_amount(m: re.Match) -> bool:
    """Залгаа бичсэн урт тоо мөнгөн дүн мөн үү."""
    raw, before = m.group(), m.string[:m.start()]
    round_ = raw.isdigit() and raw.endswith("0000")
    if raw.startswith("+"):
        return False
    if _ID_BEFORE.search(before):
        return round_ and bool(_CURRENCY.match(m.string, m.end()))
    if _CURRENCY.match(m.string, m.end()):
        return True
    if not round_ or (len(raw) == 11 and raw.startswith("976")):
        return False
    if len(raw) > 8:  # данс байж болзошгүй тул илүү «дугуй» байхыг шаардана
        return raw.endswith("00000")
    # 6–9-өөр эхэлсэн 8 оронтой тоо утас байж болзошгүй: өмнө нь мөнгөний үг байвал л дүн
    return raw[0] in "12345" or bool(_MONEY_BEFORE.search(before))


def _register(m: re.Match) -> str:
    # «өр 15000000», «нь 20000000»: 2 үсэгтэй үг + зай + дугуй дүн. Регистрийн 5–6 дахь орон нь өдөр тул 00 байдаггүй.
    # «УБ 15000000» шиг хоёулаа том үсэг, эсвэл өмнө нь «регистр» гэсэн бол эргэлзээтэй тул нууна.
    if (m.group()[2].isspace() and m.group().endswith("0000") and m.group()[1].islower()
            and not re.search(r"регистр\w*\W*$", m.string[:m.start()], re.IGNORECASE)):
        return m.group()
    return MASK


# Дараалал чухал: урт/тодорхой хэлбэрийг эхэлж барина (картын 16 оронтой тоонд утас «орохгүй»).
_PATTERNS = [
    # Имэйл
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), None),
    # Картын дугаар маягийн 16 оронтой тоо (4-4-4-4, зай/зураастай ч байж болно)
    (re.compile(r"(?<!\d)(?:\d{4}[ -]?){3}\d{4}(?!\d)"), None),
    # Регистр: 2 кирилл үсэг + 8 тоо (УБ90010112, уб 90010112)
    (re.compile(r"(?<![А-ЯЁӨҮа-яёөү])[А-ЯЁӨҮа-яёөү]{2}[\s-]?\d{8}(?!\d)"), _register),
    # Утас: (+976) + 8 оронтой тоо (9911 2233, 9911-2233)
    (re.compile(r"(?<!\d)(?<!\d[.,])(?:\+?976[\s-]?)?\d{4}[\s-]?\d{4}(?!\d|[.,]\d)"), "дүн"),
    # Данс: 9 ба түүнээс олон оронтой залгаа тоо
    (re.compile(r"(?<!\d)(?<!\d[.,])\d{9,20}(?!\d|[.,]\d)"), "дүн"),
]


def clean_pii_count(text: str) -> tuple[str, int]:
    """(цэвэрлэсэн текст, хэдэн хэсэг нуусан)."""
    total = 0
    for pat, rule in _PATTERNS:
        def repl(m, rule=rule):
            nonlocal total
            out = rule(m) if callable(rule) else m.group() if rule == "дүн" and _is_amount(m) else MASK
            total += out == MASK
            return out
        text = pat.sub(repl, text)
    return text, total


def clean_pii(text: str) -> str:
    """Утас, данс, регистр, имэйл, картын дугаарыг «[нуусан]» болгоно."""
    return clean_pii_count(text)[0]
