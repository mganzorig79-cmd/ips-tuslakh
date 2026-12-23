"""Дэлгэрэнгүй IPS-ийн дүрэм: профайл, хуваарилалт, үнэт цаасны төрөл, хэрэгтэй өгөөж."""
import itertools

import pytest
from fastapi.testclient import TestClient

import demo
import ips
import server

client = TestClient(server.app)
R = {"зорилго": "тест", "хугацаа_жил": 10, "хөрвөх_чадвар": "Бага", "чадвар": "Өндөр", "хүсэл": "Өндөр", "профайл": "Өсөлтийн"}


def plan(r=None, **d):
    return ips.build(ips.PlanRequest(үр_дүн={**R, **(r or {})}, нэмэлт=d))


def item(p, id_):
    return next(i for i in p["үнэт_цаас"] if i["id"] == id_)


def test_every_combination_is_consistent():
    """Бүх хослолд: нийлбэр 100, хүрээ зөв, хэрэгслийн хувь ангиллынхтай тэнцүү, дээшээ өөрчлөхгүй."""
    combos = itertools.product(ips.PROFILES, [None, 0.4, 1, 3, 4, 5, 7, 25], ips.LEVELS, ["Төгрөг", "Ам.доллар"],
                               [[], ["Компанийн бонд"], ["Гадаад хөрөнгө"], ["Компанийн бонд", "Гадаад хөрөнгө"]],
                               ["Байхгүй", "Туршлагатай"])
    for prof, h, liq, cur, ban, exp in combos:
        lv = ips.LEVELS[ips.PROFILES.index(prof)]
        p = plan({"профайл": prof, "чадвар": lv, "хүсэл": lv, "хугацаа_жил": h, "хөрвөх_чадвар": liq},
                 зорилгын_валют=cur, хориг=ban, туршлага=exp, эхний_дүн=10_000_000)
        ctx = (prof, h, liq, cur, ban, exp)
        assert sum(a["хувь"] for a in p["хуваарилалт"]) == 100, ctx
        assert all(a["хүрээ"][0] <= a["хувь"] <= a["хүрээ"][1] for a in p["хуваарилалт"]), ctx
        for a in p["хуваарилалт"]:
            got = sum(i["хувь"] for i in p["үнэт_цаас"] if i["ангилал"] == a["ангилал"])
            assert got == a["хувь"], (ctx, a, got)
        assert all(not i["хувь"] for i in p["үнэт_цаас"] if i["төлөв"] == "Тохиромжгүй"), ctx
        assert ips.PROFILES.index(p["профайл"]["профайл"]) <= ips.PROFILES.index(prof), ctx


def test_short_horizon_has_no_risky_assets():
    p = plan({"хугацаа_жил": 25}, хугацаа_жил=2)  # маягтын хугацаа текстээс давуу
    assert p["профайл"]["профайл"] == "Хамгаалалттай" and p["профайл"]["шалтгаан"]
    assert {a["ангилал"] for a in p["хуваарилалт"]} <= {ips.MNT, ips.GOV, ips.USD}
    assert item(p, "top20")["төлөв"] == "Тохиромжгүй"


@pytest.mark.parametrize("d,expected", [
    ({"өндөр_хүүтэй_өр": True}, "Хамгаалалттай"),
    ({"уналтад": "Бүгдийг зарна"}, "Хамгаалалттай"),
    ({"уналтад": "Хэсгийг зарна"}, "Тэнцвэртэй"),
    ({"хадгаламж": 2_000_000, "сарын_зарлага": 1_000_000}, "Тэнцвэртэй"),
    ({"ажлын_тогтвортой": "Тогтворгүй"}, "Тэнцвэртэй"),
    ({"уналтад": "Нэмж авна"}, "Өсөлтийн"),
])
def test_details_can_only_lower_profile(d, expected):
    assert plan(**d)["профайл"]["профайл"] == expected


def test_details_never_raise_profile():
    p = plan({"профайл": "Хамгаалалттай", "чадвар": "Бага", "хүсэл": "Бага"}, уналтад="Нэмж авна", хугацаа_жил=30)
    assert p["профайл"]["профайл"] == "Хамгаалалттай"


def test_required_return_math():
    assert ips.required_return(100, 100, 0, 1) == 0
    assert ips.required_return(110, 100, 0, 1) == pytest.approx(10, abs=0.01)
    assert ips.required_return(200, 100, 0, 1) == pytest.approx(100, abs=0.01)
    r = ips.required_return(30e6, 4e6, 200e3, 7)
    assert ips.future_value(4e6, 200e3, 84, (1 + r / 100) ** (1 / 12) - 1) == pytest.approx(30e6, rel=1e-6)
    assert ips.required_return(100, 0, 0, 5) is None


def test_suggested_monthly_saving_reaches_goal():
    g = plan(зорилтот_дүн=100e6, эхний_дүн=1e6, сарын_нэмэлт=0, хугацаа_жил=5, өнөөдрийн_үнээр=False)["зорилгын_шалгалт"]
    assert g["код"] == "бодит_бус"
    i = (1 + g["лавлах_хүү_татварын_дараа"] / 100) ** (1 / 12) - 1
    assert ips.future_value(1e6, g["хэрэгтэй_сарын_хуримтлал"], 60, i) == pytest.approx(100e6, rel=0.01)


def test_reserve_is_kept_out_of_portfolio():
    p = plan(хадгаламж=10e6, сарын_зарлага=2e6, эхний_дүн=9e6)
    assert p["хөрөнгө_оруулах_дүн"] == 4e6
    assert any("нөөц" in w for w in p["анхааруулга"])


def test_forbidden_never_suitable():
    p = plan(туршлага="Туршлагатай", хугацаа_жил=30)
    assert {item(p, i)["төлөв"] for i in ("crypto", "leveraged")} == {"Тохиромжгүй"}


def test_endpoint_and_demo_examples():
    for ex in demo.examples():
        fields = ips.Details.model_fields
        r = client.post("/ips-plan", json={"үр_дүн": ex["үр_дүн"], "нэмэлт": {k: v for k, v in ex["тоо"].items() if k in fields}})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["профайл"]["профайл"] == ex["үр_дүн"]["профайл"], ex["id"]
        assert len(d["баримт"]) == 8 and all(v for s in d["баримт"] for _, v in s["мөр"])


@pytest.mark.parametrize("bad", [{"хугацаа_жил": -1}, {"эхний_дүн": -5}, {"туршлага": "???"}, {"нас": 5}])
def test_bad_input_rejected(bad):
    assert client.post("/ips-plan", json={"үр_дүн": R, "нэмэлт": bad}).status_code == 422


# ---------- Demo Day, үе шат 1 ----------
def goal(**d):
    return plan(**d)["зорилгын_шалгалт"]


def test_goal_uses_amount_left_after_reserve():
    p = plan(эхний_дүн=20e6, хадгаламж=20e6, сарын_зарлага=5e6, зорилтот_дүн=50e6, хугацаа_жил=10, сарын_нэмэлт=0)
    g = p["зорилгын_шалгалт"]
    assert p["хөрөнгө_оруулах_дүн"] == 5e6 and g["өөрийн_хуримтлал"] == 5e6
    assert g["инфляцгүй_өгөөж"] == pytest.approx(25.9, abs=0.05)  # 9.6% биш


def test_goal_in_todays_prices_is_default():
    g = goal(зорилтот_дүн=30e6, хугацаа_жил=7, эхний_дүн=4e6, сарын_нэмэлт=200e3)
    assert g["өнөөдрийн_үнээр"] is True
    assert g["хэрэгтэй_өгөөж"] == pytest.approx(20, abs=0.1) and g["код"] == "бодит_бус"
    assert g["инфляцгүй_өгөөж"] == pytest.approx(8.8, abs=0.05)
    assert g["тооцсон_дүн"] == pytest.approx(30e6 * 1.07 ** 7, abs=1)
    i = (1 + 0.108) ** (1 / 12) - 1  # 12% хүү, 10% татвар
    assert ips.future_value(4e6, g["хэрэгтэй_сарын_хуримтлал"], 84, i) == pytest.approx(g["тооцсон_дүн"], rel=0.01)


def test_goal_in_future_prices_uses_entered_amount():
    g = goal(зорилтот_дүн=30e6, хугацаа_жил=7, эхний_дүн=4e6, сарын_нэмэлт=200e3, өнөөдрийн_үнээр=False)
    assert g["тооцсон_дүн"] == 30e6 and g["хэрэгтэй_өгөөж"] == pytest.approx(8.8, abs=0.05)
    assert g["код"] == "боломжтой"


@pytest.mark.parametrize("profile,level", [("Өсөлтийн", "Өндөр"), ("Тэнцвэртэй", "Дунд"), ("Хамгаалалттай", "Бага")])
def test_unknown_horizon_is_guarded(profile, level):
    p = plan({"хугацаа_жил": None, "профайл": profile, "чадвар": level, "хүсэл": level}, эхний_дүн=10e6)
    assert p["профайл"]["чадвар"] in ("Бага", "Дунд")
    got = {a["ангилал"]: a["хувь"] for a in p["хуваарилалт"]}
    assert not {ips.TOP, ips.INTL, ips.GOLD} & set(got) and sum(got.values()) == 100
    assert "Хугацаа тодорхойгүй" in p["анхааруулга"][0]
    for id_ in ("top20", "intl_etf", "gold_etf"):
        assert item(p, id_)["төлөв"] == "Тохиромжгүй"


@pytest.mark.parametrize("d,ability", [
    ({"сарын_орлого": 2e6, "сарын_зарлага": 2e6}, "Бага"),
    ({"сарын_орлого": 0, "сарын_зарлага": 1e6}, "Бага"),
    ({"сарын_орлого": 1e6, "нийт_өр": 36e6}, "Өндөр"),       # яг 3 дахин: дүрэм үйлчлэхгүй
    ({"сарын_орлого": 1e6, "нийт_өр": 37e6}, "Дунд"),
    ({"сарын_орлого": 1e6, "нийт_өр": 72e6}, "Дунд"),
    ({"сарын_орлого": 1e6, "нийт_өр": 73e6}, "Бага"),
    ({"нас": 64}, "Өндөр"),
    ({"нас": 65}, "Дунд"),
    # Дутуу мэдээлэл, 0 орлого: алгасна
    ({"сарын_орлого": 0, "нийт_өр": 50e6}, "Өндөр"),
    ({"нийт_өр": 50e6}, "Өндөр"),
    ({"сарын_зарлага": 5e6}, "Өндөр"),
])
def test_income_debt_age_rules(d, ability):
    fp = plan(**d)["профайл"]
    assert fp["чадвар"] == ability
    assert bool(fp["шалтгаан"]) == (ability != "Өндөр")
    assert all("таамаг дүрэм" in s for s in fp["шалтгаан"])


def test_new_rules_never_raise():
    p = plan({"профайл": "Хамгаалалттай", "чадвар": "Бага", "хүсэл": "Бага"}, нас=70, сарын_орлого=1e6, нийт_өр=40e6)
    assert p["профайл"]["профайл"] == "Хамгаалалттай" and p["профайл"]["чадвар"] == "Бага"


@pytest.mark.parametrize("id_,code", [("tentsvertei", "боломжтой"), ("osoltiin", "боломжтой"), ("zorchiltei", "бодит_бус")])
def test_demo_example_verdicts(id_, code):
    ex = next(e for e in demo.examples() if e["id"] == id_)
    t = ex["тоо"]
    p = ips.build(ips.PlanRequest(үр_дүн=ex["үр_дүн"], нэмэлт={k: v for k, v in t.items() if k in ips.Details.model_fields}))
    assert p["зорилгын_шалгалт"]["код"] == code
    if code == "боломжтой":
        assert 0 < t["сарын_нэмэлт"] <= t["сарын_орлого"] - t["сарын_зарлага"]
        assert not any("Сарын хуримтлал чинь" in w for w in p["анхааруулга"])


# ---------- Үе шат 3A ----------
def test_every_base_weight_has_a_reason():
    readme = (ips.config.BASE_DIR / "README.md").read_text(encoding="utf-8")
    for prof, mix in ips.BASE.items():
        assert set(ips.BASE_WHY[prof]) == set(mix), prof
        for c, why in ips.BASE_WHY[prof].items():
            assert why.endswith(".") and f"| {c} | {mix[c]}% | {why} |" in readme, (prof, c)
    assert "Сургалтын таамаг" in ips.BASE_NOTE and "Сургалтын таамаг" in readme


def test_allocation_basis_shows_base_and_final_weight():
    b = {x["ангилал"]: x for x in plan({"хугацаа_жил": 25}, хугацаа_жил=4)["хувийн_үндэслэл"]}  # Тэнцвэртэй, 4 жил
    assert (b[ips.TOP]["суурь"], b[ips.TOP]["хувь"]) == (15, 0) and b[ips.TOP]["шалтгаан"] == ips.BASE_WHY["Тэнцвэртэй"][ips.TOP]
    assert (b[ips.GOV]["суурь"], b[ips.GOV]["хувь"]) == (25, 40)


@pytest.mark.parametrize("r,d,ability,will", [
    ({}, {}, ["«Өндөр» гэж уншсан", "Хугацаа 10 жил"], ["«Өндөр» гэж уншсан", "сонговол"]),
    ({}, {"хугацаа_жил": 2}, ["«Өндөр» гэж уншсан", "Хугацаа 2 жил", "«Бага»"], []),
    ({}, {"хадгаламж": 30e6, "сарын_зарлага": 5e6, "ажлын_тогтвортой": "Тогтвортой"}, ["нөөц мөнгө 6 сарын зарлага", "тогтвортой орлого"], []),
    ({}, {"уналтад": "Бүгдийг зарна"}, [], ["«Өндөр» гэж уншсан", "бүгдийг зарна", "«Бага»"]),
    ({"чадвар": "Бага", "хүсэл": "Бага", "профайл": "Хамгаалалттай"}, {"уналтад": "Нэмж авна", "ажлын_тогтвортой": "Тогтворгүй"},
     ["«Бага» гэж уншсан", "тогтворгүй орлого", "нийцнэ"], ["«Бага» гэж уншсан", "өсгөхгүй"]),
])
def test_levels_are_explained_from_user_input(r, d, ability, will):
    fp = plan(r, **d)["профайл"]
    assert all(t in fp["чадварын_тайлбар"] for t in ability), fp["чадварын_тайлбар"]
    assert all(t in fp["хүслийн_тайлбар"] for t in will), fp["хүслийн_тайлбар"]
    for t in (fp["чадварын_тайлбар"], fp["хүслийн_тайлбар"]):
        assert 1 <= t.count(". ") + 1 <= 2 and t.endswith(".")


# ---------- Стресс хувилбар ----------
def stress(mix, invest=4_000_000, horizon=7, currency="Төгрөг"):
    full = {c: mix.get(c, 0) for c in ips.CLASSES}
    return {s["id"]: s for s in ips.stress_tests(full, invest, horizon, currency)}


def test_stress_scenarios_hand_calculated():
    s = stress(ips.BASE["Тэнцвэртэй"])
    assert list(s) == ["хувьцаа", "ханш", "хүү"]
    assert (s["хувьцаа"]["хувь"], s["хувьцаа"]["дүн"]) == (-5.0, -200_000)      # (15 + 10) × 20%
    assert (s["ханш"]["хувь"], s["ханш"]["дүн"]) == (4.4, 176_471)              # (10 + 10 + 5) × (1/0.85 − 1)
    assert s["хүү"]["дүн"] == -114_000                                           # 25 × 3 жил × 3 + 10 × 2 жил × 3


def test_weaker_tugrik_raises_dollar_assets_in_tugrik():
    assert stress({ips.USD: 100})["ханш"]["хувь"] == 17.6 and stress({ips.MNT: 100})["ханш"]["хувь"] == 0
    assert "зорилтот дүн" in stress({ips.USD: 100}, currency="Ам.доллар")["ханш"]["тайлбар"]
    assert "зорилтот дүн" not in stress({ips.USD: 100})["ханш"]["тайлбар"]


def test_rate_shock_uses_no_bond_longer_than_horizon():
    assert stress({ips.GOV: 100}, horizon=1)["хүү"]["хувь"] == -3.0
    assert stress({ips.GOV: 100}, horizon=None)["хүү"]["хувь"] == -9.0


def test_stress_without_amount_has_no_tugrik_value():
    assert all(s["дүн"] is None for s in stress({ips.TOP: 100}, invest=None).values())


def test_stress_assumptions_are_complete_and_old_scenario_unchanged():
    mk = ips.market()
    for s in mk["стресс_хувилбар"]["хувилбарууд"]:
        assert set(s["ангилал"]) == set(ips.CLASSES)
        assert all(a["тайлбар"].endswith(".") for a in s["ангилал"].values())
    p = plan(хугацаа_жил=7, эхний_дүн=4e6)
    assert len(p["стресс"]) == 3 and p["стресс_тэмдэглэл"].startswith("Таамаг, прогноз биш")
    mix = {a["ангилал"]: a["хувь"] for a in p["хуваарилалт"]}
    assert p["хямралын_бууралт"] == round(sum(v * mk["хямралын_таамаг"][c] for c, v in mix.items()) / 100, 1)
    assert mk["хямралын_таамаг"][ips.TOP] == 40 and mk["хямралын_таамаг"][ips.USD] == 5


def test_reasons_cover_every_risk_and_admit_no_source():
    text = " ".join(w for p in ips.BASE_WHY.values() for w in p.values()).lower()
    for word in ("хугацаа", "амархан ав", "инфляц", "ханш", "хүү өсвөл", "төлөхгүй", "зах зээл"):
        assert word in text, word
    assert "Эх сурвалж байхгүй" in ips.BASE_NOTE


def test_explanation_never_mentions_missing_input():
    fp = plan()["профайл"]  # хугацаанаас өөр юу ч оруулаагүй
    for w in ("нөөц", "орлого", "өр", "нас", "зарлага"):
        assert w not in fp["чадварын_тайлбар"].split(". ", 1)[1].lower().replace("хугацаа", "").split()
    assert "гэсэн" not in fp["хүслийн_тайлбар"]


# ---------- Үе шат 3B ----------
def test_example_reserve_text_matches_numbers():
    import demo
    ex = demo.examples()[0]
    months = ex["тоо"]["хадгаламж"] / ex["тоо"]["сарын_зарлага"]
    assert f"{months:g} сарын зардалтай тэнцэх нөөц" in ex["текст"]


def test_first_step_fixes_the_biggest_problem():
    assert "Өндөр хүүтэй" in plan(өндөр_хүүтэй_өр=True, зорилтот_дүн=1e9, хугацаа_жил=5)["алхам"][0]
    assert "өөрчилнө" in plan(зорилтот_дүн=1e9, хугацаа_жил=5)["алхам"][0]          # бодит бус зорилго
    assert "хэдэн жилийн дараа" in plan({"хугацаа_жил": None}, хугацаа_жил=None)["алхам"][0]
    assert "нөөц" in plan(хугацаа_жил=7)["алхам"][0].lower()


def test_conflict_review_is_in_the_document():
    row = lambda p: dict(p["баримт"][7]["мөр"])["Хянах давтамж"]
    assert row(plan({"зөрчил": True}, хугацаа_жил=7)).startswith("3 сарын дараа")
    assert row(plan(хугацаа_жил=7)).startswith("Жилд нэг удаа")


def test_document_date_is_mongolian_even_on_a_utc_server(monkeypatch):
    # UTC 12-25 18:00 = Улаанбаатарт 12-26 02:00
    from datetime import datetime, timezone

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(ips, "datetime", Clock, raising=False)
    assert ips.today_mn().isoformat() == "2026-12-26"
    source = open(ips.__file__, encoding="utf-8").read()
    assert "date.today()" not in source and '"огноо": today_mn().isoformat()' in source
