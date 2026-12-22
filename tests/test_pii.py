"""clean_pii(): LLM руу явахаас өмнө хувийн мэдээллийг «[нуусан]» болгоно."""
from pii import MASK, clean_pii, clean_pii_count


def test_phone_numbers_masked():
    for raw in ["99112233", "9911 2233", "9911-2233", "+976 8811-2233", "+97688112233"]:
        out = clean_pii(f"Утас: {raw}. Залгаарай")
        assert out == f"Утас: {MASK}. Залгаарай", raw


def test_register_number_masked():
    assert clean_pii("Регистр УБ90010112 байна") == f"Регистр {MASK} байна"
    assert clean_pii("регистр: уб 90010112,") == f"регистр: {MASK},"
    assert clean_pii("ЧӨ-85121514") == MASK


def test_email_masked():
    assert clean_pii("Имэйл: bat.erdene+ips@gmail.com руу") == f"Имэйл: {MASK} руу"
    assert clean_pii("name_1@company.co.mn.") == f"{MASK}."


def test_card_number_masked_as_one():
    for raw in ["4111111111111111", "4111 1111 1111 1111", "4111-1111-1111-1111"]:
        text, n = clean_pii_count(f"Карт {raw} дээр")
        assert text == f"Карт {MASK} дээр", raw
        assert n == 1, "16 оронтой тоог нэг удаа л нуух ёстой (утас гэж хоёр хуваахгүй)"


def test_amounts_and_normal_text_kept():
    text = ("3 жилийн дараа байр авна. Сард 500 мянга хадгална. 50000000 төгрөг, "
            "80 000 000₮, 5,000,000 төгрөг, 12.5 хувь, 2026 он, 25 сая.")
    assert clean_pii(text) == text


def test_round_amounts_without_currency_kept():
    for text in ["хадгаламж 15000000 байгаа", "10000000-г 5 жилд өсгөнө", "85000000 төгрөг",
                 "хадгаламж 85000000 байгаа", "өр 15000000 төгрөг бий", "хуримтлал нь 20000000 болсон",
                 "дансанд 15000000 байгаа", "1500000000 хуримтлуулна"]:
        assert clean_pii(text) == text


def test_phone_and_account_masked():
    assert clean_pii("99112233") == MASK
    assert clean_pii("утас 9911-2233") == f"утас {MASK}"
    assert clean_pii("+976 88112233") == MASK
    assert clean_pii("данс 5012345678") == f"данс {MASK}"
    assert clean_pii("дансны дугаар: 5012345678.") == f"дансны дугаар: {MASK}."
    assert clean_pii("5012345678 руу шилжүүл") == f"{MASK} руу шилжүүл"


def test_doubtful_numbers_are_masked():
    for raw in ["99000000", "88110000", "70001234", "12345678", "97699000000", "5012340000"]:  # утас байж болзошгүй
        assert clean_pii(f"{raw} гэсэн") == f"{MASK} гэсэн", raw
    assert clean_pii("утас 15000000") == f"утас {MASK}"
    assert clean_pii("данс 5000000000") == f"данс {MASK}"
    assert clean_pii("регистр УБ 90010000") == f"регистр {MASK}"


def test_register_versus_amount():
    for raw in ["УБ90010112", "уб90010112", "уб 90010112", "УБ-90010112"]:
        assert clean_pii(f"{raw} байна") == f"{MASK} байна", raw
    assert clean_pii("регистр: өр90010112") == f"регистр: {MASK}"
    for raw in ["өр 90010112", "өр90010000", "УБ 15000000"]:  # эргэлзээтэй → нууна
        assert "9001" not in clean_pii(raw) and "15000000" not in clean_pii(raw), raw
    for text in ["өр 15000000", "нь 20000000", "Өр 15000000 байгаа"]:
        assert clean_pii(text) == text
