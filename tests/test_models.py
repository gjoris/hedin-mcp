import pytest

from hedin_mcp import models, parse


def ev(brand, model, version, year=2023, **kw):
    return {"brand": brand, "model": model, "type": version, "fuel": "Elektrisch",
            "attributes": {"bouwjaar": year}, "full_name": f"{brand} {model} {version}", **kw}


@pytest.mark.parametrize(
    "brand,model,version,year,kwh,kind",
    [
        ("Mercedes-Benz", "EQA", "250 AMG Line | Navigatie", 2021, 66.5, "usable"),
        ("Mercedes-Benz", "EQA", "250+ Luxury Line", 2025, 70.5, "usable"),
        ("Mercedes-Benz", "EQB", "300 4MATIC AMG Line", 2022, 66.5, "usable"),
        ("Mercedes-Benz", "EQB", "250+ AMG Line", 2025, 70.5, "usable"),
        ("Mercedes-Benz", "EQC", "400 4MATIC", 2020, 80, "usable"),
        ("Mercedes-Benz", "CLA", "250+ SHOOTING BRAKE AMG LINE ELECTRIC", 2026, 85, "usable"),
        ("Mercedes-Benz", "CLA", "200 BUSINESS LINE ELECTRIC", 2026, 58, "usable"),
        ("Mercedes-Benz", "EQE", "350 4MATIC SUV AMG Line", 2024, 90.6, "usable"),
        ("Mercedes-Benz", "EQE", "SUV 350 4MATIC AMG Line", 2023, 90.6, "usable"),
        ("Smart", "#1", "BEV Premium", 2024, 62, "usable"),
        ("Smart", "#3 Pro", "BEV 66KWH PRO+", 2024, 62, "usable"),
        ("Smart", "#3", "Pro", 2024, 47, "usable"),
        ("Smart", "#5", "Pro+", 2025, 94, "usable"),
        ("firefly", "firefly", "Select", 2025, 41.2, "usable"),
        ("Toyota", "bZ4X", "Style", 2023, 71.4, "gross"),
        ("Toyota", "bZ4X", "Touring 2WD Business", 2025, 71, "usable"),
        ("BYD", "SEAL", "Excellence-AWD", 2024, 82.5, "usable"),
        ("Lotus", "Emeya", "S", 2026, 98.9, "usable"),
    ],
)
def test_battery_rules(brand, model, version, year, kwh, kind):
    r = models.battery_rule(ev(brand, model, version, year))
    assert r is not None and (r.kwh, r.kind) == (kwh, kind) and r.source.startswith("http")


@pytest.mark.parametrize(
    "brand,model,version,year",
    [
        ("Mercedes-Benz", "EQE", "350+ Berline AMG Line", 2022),  # sedan capacity unresolved
        ("Mercedes-Benz", "EQE", "SUV 350+ STAR EDITION", 2026),  # outside the year range
        ("Mercedes-Benz", "C-Klasse", "400 4MATIC ELECTRIC", 2026),
        ("Toyota", "bZ4X", "Style", 2026),  # facelift: three batteries
        ("Lexus", "RZ", "350e Executive Line", 2025),
    ],
)
def test_no_rule(brand, model, version, year):
    assert models.battery_rule(ev(brand, model, version, year)) is None


def test_year_ranges_need_a_year():
    doc = ev("Toyota", "bZ4X", "Style")
    doc["attributes"] = {"bouwjaar": "?"}
    assert models.battery_rule(doc) is None
    doc["attributes"] = []
    assert models.battery_rule(doc) is None


def test_listing_text_wins_over_a_rule():
    b = parse.battery(ev("Smart", "#1", "BEV 66KWH PRO+", 2024))
    assert b["capacity_kwh"] == 66 and b["capacity_source"] == "title"


def test_a_rule_fills_a_missing_capacity():
    b = parse.battery(ev("Mercedes-Benz", "EQB", "250 Luxury Line"))
    assert b["capacity_kwh"] == 66.5 and b["capacity_kind"] == "usable"
    assert b["capacity_source"] == "model rule: " + models.MB_EQB_BE


def test_rules_only_apply_to_electric_cars():
    doc = ev("Mercedes-Benz", "GLC", "400 4MATIC AMG Line", 2026, fuel="Hybride")
    assert parse.battery(doc)["capacity_kwh"] is None
