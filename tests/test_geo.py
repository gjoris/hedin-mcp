from hedin_mcp import geo


def test_known_and_fallback_postcodes():
    assert geo.lookup("2590")[0]
    assert geo.lookup(" 2590 ") == geo.lookup(2590)
    # a postcode missing from the table falls back to a lower one in the same hundred
    missing = next(str(n) for n in range(1001, 9999) if str(n) not in geo.postcodes() and str((n // 100) * 100) in geo.postcodes())
    assert geo.lookup(missing) is not None


def test_unknown_postcodes():
    assert geo.lookup("abc") is None
    assert geo.lookup("0000") is None
    assert geo.lookup("0001") is None


def test_haversine():
    assert geo.haversine_km(51.0, 4.0, 51.0, 4.0) == 0
    assert 110 < geo.haversine_km(50.0, 4.0, 51.0, 4.0) < 112


def test_hedin_places_resolve_to_their_site_postcodes():
    assert geo.place("Kapellen")[0] == "2950"  # not Kapellen 3381 in Limburg
    assert geo.place(" sint-niklaas ")[0] == "9100"
    assert geo.place("Antwerpen (Linkeroever)")[0] == "2050"
    for name in geo.PLACE_POSTCODES:
        assert geo.place(name) is not None, name


def test_other_places_fall_back_to_the_postcode_table():
    assert geo.place("Mechelen")[0] == "2800"


def test_unknown_places():
    assert geo.place(None) is None
    assert geo.place("") is None
    assert geo.place("Op afroep beschikbaar") is None
