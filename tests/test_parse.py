import json

import pytest

from hedin_mcp import parse
from tests.fakesite import FIX, saved_stock


@pytest.fixture(scope="module")
def stock():
    return {d["code"]: d for d in saved_stock()}


def page(name):
    return (FIX / name).read_text("utf-8")


def doc(**kw):
    base = {"code": "1", "fuel": "Elektrisch", "type": "", "options": [], "attributes": {}}
    base.update(kw)
    return base


# ---------------------------------------------------------------- helpers

def test_norm_folds_accents_and_punctuation():
    assert parse.norm("Mercedes-Benz  Één #3 Pro+") == "mercedes benz een #3 pro+"
    assert parse.norm(None) == ""


@pytest.mark.parametrize("v,want", [(5, 5), (5.7, 5), ("€ 1.449", 1449), ("-", None), (None, None), (True, None)])
def test_int(v, want):
    assert parse._int(v) == want


def test_positive_and_date():
    assert parse._positive(0) is None and parse._positive(7) == 7
    assert parse._date({"date": "2023-12-20 00:00:00.000000"}) == "2023-12-20"
    assert parse._date("2024-01-02") == "2024-01-02"
    assert parse._date(None) is None


def test_attrs_and_strings_tolerate_odd_types():
    assert parse._attrs({"attributes": []}) == {}
    assert parse._strings("x") == []
    assert parse._strings(["a", 1, {"x": 1}]) == ["a", "1"]


def test_title_tags_dedupe_and_skip_the_version(stock):
    tags = parse.title_tags(stock["96005594"])
    assert tags[0] == "Dodehoekassistent" and "Parkeer Pack" in tags
    assert "250 Luxury Line" not in tags
    assert parse.title_tags({"type": "250 | A | A", "attributes": {"toevoeging": "| B |"}}) == ["A", "B"]


# ------------------------------------------------------------------ config

def test_parse_config_from_the_overview_page():
    cfg = parse.parse_config(page("used_overview.html"))
    assert cfg == {
        "host": "zvearljk26ysf5php-1.a2.typesense.net",
        "apiKey": parse.DEFAULT_CONFIG["apiKey"],
        "collections": {"vehicles": "hedinautomotive_nl_vehicles_be"},
    }


@pytest.mark.parametrize(
    "attr",
    [
        None,
        "not json",
        "[1]",
        json.dumps({"host": "evil.example.com", "apiKey": "k", "collections": {"vehicles": "v"}}),
        json.dumps({"host": "a.typesense.net", "apiKey": "k k", "collections": {"vehicles": "v"}}),
        json.dumps({"host": "a.typesense.net", "apiKey": "k", "collections": []}),
    ],
)
def test_parse_config_rejects_bad_or_foreign_settings(attr):
    html_page = "<div></div>" if attr is None else f'<div data-typesense-config="{attr.replace(chr(34), "&quot;")}"></div>'
    assert parse.parse_config(html_page) is None


# ------------------------------------------------------------------ search

def test_parse_search():
    r = parse.parse_search(json.dumps({"found": 2, "hits": [{"document": {"code": "1"}}, {"x": 1}, "junk"]}))
    assert r == {"found": 2, "docs": [{"code": "1"}]}


@pytest.mark.parametrize("text,match", [("<html>", "no JSON"), ("[]", "unexpected"), ('{"hits": 3}', "unexpected")])
def test_parse_search_errors(text, match):
    with pytest.raises(ValueError, match=match):
        parse.parse_search(text)


# --------------------------------------------------------------- equipment

def test_heat_pump_from_options_list(stock):
    f = parse.heat_pump(stock["96005594"])
    assert f["present"] is True and f["status"] == "yes" and f["source"] in ("options list", "site feature list")


def test_heat_pump_negation_and_unknown():
    assert parse.heat_pump(doc(options=["Zonder warmtepomp"]))["status"] == "no"
    f = parse.heat_pump(doc())
    assert f == {"present": None, "status": "not mentioned", "note": "not in the dealer's options list; ask the dealer"}
    assert "note" not in parse.heat_pump(doc(fuel="Diesel"))
    assert parse.heat_pump(doc(options=["Heat pump"]))["status"] == "yes"


@pytest.mark.parametrize(
    "options,status,present",
    [
        (["Trekhaak"], "fitted", True),
        (["Aanhangwagenkoppeling met vaste kogel"], "fitted", True),
        (["Electric tow bar"], "fitted", True),
        (["Voorbereiding trekhaak"], "prepared", False),
        (["Voorbereiding trekhaak", "Trekhaak elektrisch inklapbaar"], "fitted", True),
        (["Trekhaak (accessoire)"], "accessory", True),
        (["Zonder trekhaak"], "no", False),
        (["Aanhangwagengewicht 2500 kg", "Stabiliteitsprogramma aanhangwagen"], "not mentioned", None),
        ([], "not mentioned", None),
    ],
)
def test_tow_hitch(options, status, present):
    f = parse.tow_hitch(doc(options=options))
    assert (f["status"], f["present"]) == (status, present)


@pytest.mark.parametrize(
    "options,status",
    [
        (["360° Camera"], "yes"),
        (["360 parking camera 3D verbeterde weergave"], "yes"),
        (["Parkeerpakket met 360°-camera"], "yes"),
        (["rondomzicht camera"], "yes"),
        (["360 graden camera"], "yes"),
        (["PREPARATION - SURROUND VIEW SYSTEM (SVS)"], "prepared"),
        (["PREPARATION - SURROUND VIEW SYSTEM (SVS)", "360° camera"], "yes"),
        (["GUARD 360 ° Vehicle protection", "Handgeschakelde zesversnellingsbak ECO Gear 360"], "not mentioned"),
        (["Achteruitrijcamera"], "not mentioned"),
    ],
)
def test_camera_360(options, status):
    assert parse.camera_360(doc(options=options))["status"] == status


def test_title_highlights_count_as_a_source():
    f = parse.camera_360(doc(type="250 | 360° Camera | Trekhaak"))
    assert f["source"] == "title highlight"
    assert parse.tow_hitch(doc(type="x", attributes={"toevoeging": "| Trekhaak |"}))["status"] == "fitted"


def test_site_feature_list_counts_as_a_source():
    f = parse.heat_pump(doc(attributes={"normalized_accessories": ["Warmtepomp"]}))
    assert f["source"] == "site feature list"


# ----------------------------------------------------------------- battery

def test_battery_from_title_and_attributes(stock):
    b = parse.battery(stock["83008784"])  # Smart #1 BEV 66KWH, SoH 99
    assert b["capacity_kwh"] == 66 and b["capacity_source"] == "title" and b["state_of_health_pct"] == 99


def test_battery_from_options_and_decimal():
    b = parse.battery(doc(full_name="X", options=["Batterij 73,1 kWh"], attributes={"geschikt_voor_snelladen": "Ja"}))
    assert b["capacity_kwh"] == 73.1 and b["capacity_source"] == "options list" and b["fast_charging"] is True


def test_battery_ignores_implausible_numbers_and_zeros():
    b = parse.battery(doc(full_name="Lader 7 kWh", options=["999 kWh"], attributes={"accu_conditie": 0}))
    assert b["capacity_kwh"] is None and "capacity_source" not in b and b["state_of_health_pct"] is None
    assert b["fast_charging"] is None


# --------------------------------------------------------------- summaries

def test_location_of_a_site(stock):
    loc = parse.location(stock["34707406"])
    assert loc["city"] == "Lier" and loc["postcode"] == "2500" and not loc["central_stock"]


def test_location_of_central_stock(stock):
    loc = parse.location(stock["37368508"])
    assert loc["central_stock"] and loc["city"] is None and "lat" not in loc and "note" in loc


def test_location_unknown_place():
    loc = parse.location(doc(attributes={"plaatsnaam": "Nergenshuizen", "vestiging": "X"}))
    assert loc["city"] == "Nergenshuizen" and "lat" not in loc
    assert parse.location(doc())["city"] is None


@pytest.mark.parametrize(
    "attrs,ev,status",
    [
        ({}, {}, "available"),
        ({"gereserveerd": 1}, {}, "reserved"),
        ({}, {"reserved": True}, "reserved"),
        ({"verwacht": 1}, {}, "expected"),
        ({"verkocht": 1, "gereserveerd": 1}, {}, "sold"),
    ],
)
def test_reservation(attrs, ev, status):
    assert parse.reservation(doc(attributes=attrs, enrichedValues=ev))["status"] == status


def test_reservation_label_and_odd_enriched_values():
    r = parse.reservation(doc(label="Op afroep beschikbaar", enrichedValues=[]))
    assert r == {"status": "available", "reserved": False, "label": "Op afroep beschikbaar"}


def test_summary(stock):
    c = parse.summary(stock["96005594"])
    assert c["id"] == "96005594" and c["title"] == "Mercedes-Benz EQB 250 Luxury Line"
    assert c["condition"] == "used" and c["price_eur"] == 33990 and c["year"] == 2023
    assert c["heat_pump"] == "yes" and c["location"]["city"] == "Sint-Niklaas"
    assert c["url"].startswith("https://www.hedinautomotive.be/nl/")


def test_summary_of_a_new_car_and_odd_state(stock):
    assert parse.summary(stock["78846378"])["condition"] == "new"
    assert parse.summary(doc(state="Demo"))["condition"] == "demo"
    assert parse.summary(doc())["condition"] is None


def test_foreign_urls_are_dropped():
    assert parse.doc_url({"url": "https://evil.example/p/1"}) is None
    assert parse.doc_url({"url": "https://www.hedinautomotive.be/nl/p/1?x=1"}) is None
    assert parse.doc_url({"slug": "https://www.hedinautomotive.be/nl/nl/occasion/p/1/x"}).endswith("/x")


# ------------------------------------------------------------- detail page

def test_parse_detail_of_a_certified_used_car():
    p = parse.parse_detail(page("detail_eqb_sint_niklaas.html"))
    assert p["dealer"] == "Mercedes-Benz Hedin Automotive Sint-Niklaas"
    assert p["address"] == "Industriepark-Noord 2, 9100 Sint-Niklaas" and p["postcode"] == "9100"
    assert p["phone"] == "+32 3 777 99 99"
    assert p["vin"] == "W1N9M0BB8PN029536" and p["schema_availability"] == "InStock"
    assert p["specs"]["Intern nummer"] == "VEH-369745"
    names = [(x["name"], x["price_eur"], x["warranty"]) for x in p["service_packages"]]
    assert names == [
        ("Mercedes-Benz Certified", 0, "2 jaar Certified garantie"),
        ("Comfort", 649, "1 jaar"),
        ("Exclusive", 1449, "2 jaar"),
    ]


def test_parse_detail_of_a_budget_package():
    p = parse.parse_detail(page("detail_xpeng_g6_maldegem.html"))
    assert p["service_packages"] == [
        {"name": "Budget", "price_eur": 0, "warranty": "1 jaar", "perks": {"Garantietermijn": "1 jaar", "Omruil garantie": "15 dagen"}}
    ]


def test_parse_detail_of_central_stock_has_no_location():
    p = parse.parse_detail(page("detail_gla_central_stock.html"))
    assert "dealer" not in p and "phone" not in p and "service_packages" not in p and p["vin"]


def test_parse_detail_tolerates_odd_pages():
    odd = (
        '<script type="application/ld+json">not json</script>'
        '<script type="application/ld+json">[{"@type": "Organization"}]</script>'
        '<script type="application/ld+json">{"@type": "Car", "vehicleIdentificationNumber": "short", "offers": []}</script>'
        '<div id="vehicle-location"><span class="h5">Locatie</span><p class="mb-1">X</p><p class="mb-3">Nowhere</p></div>'
    )
    p = parse.parse_detail(odd)
    assert p == {"dealer": "X", "address": "Nowhere", "postcode": None}
    assert parse.parse_detail("") == {}


def test_detail_merges_page_facts(stock):
    d = parse.detail(stock["96005594"], parse.parse_detail(page("detail_eqb_sint_niklaas.html")))
    assert d["heat_pump"]["status"] == "yes" and d["options"] and d["features"]
    assert d["location"]["address"].startswith("Industriepark") and d["location"]["phone"]
    assert d["location"]["postcode"] == "9100"
    assert d["warranty"]["included"] == "2 jaar Certified garantie"
    assert d["warranty"]["included_package"] == "Mercedes-Benz Certified"
    assert d["vin"] == "W1N9M0BB8PN029536" and d["internal_number"] == "VEH-369745"
    assert d["page_read"] is True and d["listed_since"]


def test_detail_without_a_page(stock):
    d = parse.detail(stock["37368508"], None)
    assert d["page_read"] is False and d["warranty"]["included"] is None and d["warranty"]["packages"] == []
    assert "manufacturer" in d["warranty"]["note"] and "vin" not in d


def test_detail_with_unknown_postcode_and_no_created():
    d = parse.detail(doc(), {"postcode": "0000", "dealer": "Y"})
    assert d["location"]["dealer"] == "Y" and "lat" not in d["location"] and "listed_since" not in d


def test_a_highlight_cut_off_by_the_site_is_marked(stock):
    tags = parse.title_tags(stock["34707406"])  # version text cut at 255 characters
    assert tags[-1] == "Park…" and "Navigatie" in tags


def test_a_short_title_is_not_marked():
    assert parse.title_tags({"type": "250 | Parkeer Pack"}) == ["Parkeer Pack"]
    assert parse.title_tags({"type": "x" * 260 + " | Navigatie |"}) == ["Navigatie"]


@pytest.mark.parametrize("version,fuel,warn", [
    ("317 CDI PANEL VAN", "Elektrisch", True),
    ("1.5 TSI Life", "Elektrisch", True),
    ("Diesel Business", "Elektrisch", True),
    ("317 CDI PANEL VAN", "Diesel", False),
    ("250+ AMG Line | Trekhaak", "Elektrisch", False),
])
def test_fuel_warning(version, fuel, warn):
    w = parse.fuel_warning(doc(type=version, fuel=fuel))
    assert (w is not None) is warn
