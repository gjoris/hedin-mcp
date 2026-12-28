"""Step definitions for the behaviour scenarios in tests/features."""

import asyncio

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from hedin_mcp import parse, server
from tests.fakesite import FakeSite, clone, saved_stock

scenarios("features")

PAGE_KEY = "pageKey123"


@pytest.fixture
def ctx():
    return {}


@given("the Hedin site has the saved stock", target_fixture="site")
def site(monkeypatch):
    s = FakeSite(saved_stock())
    s.overview = s.overview.replace(parse.DEFAULT_CONFIG["apiKey"], PAGE_KEY)
    s.valid_keys.add(PAGE_KEY)
    monkeypatch.setattr(server, "fetcher", s)
    return s


@given(parsers.parse("the stock is copied to {n:d} cars"))
def copied(site, n):
    base = site.docs
    site.docs = [clone(base[i % len(base)], str(10_000_000 + i)) for i in range(n)]


@given(parsers.parse("car {i:d} repeats car {j:d}"))
def repeats(site, i, j):
    site.docs[i - 1] = site.docs[j - 1]


@given(parsers.parse("the page limit is {n:d}"))
def page_limit(monkeypatch, n):
    monkeypatch.setattr(server, "MAX_PAGES", n)


@given(parsers.parse('car "{code}" has no price'))
def no_price(site, code):
    next(d for d in site.docs if d["code"] == code)["price"] = 0


@given(parsers.parse('car "{code}" is a "{version}" listed as electric'))
def combustion_as_ev(site, code, version):
    d = next(d for d in site.docs if d["code"] == code)
    d["type"], d["fuel"] = version, "Elektrisch"


@given(parsers.parse('the stock search fails with "{message}"'))
def search_fails(site, message):
    site.fail_search = message


@given("the overview page fails")
def overview_fails(site):
    site.overview = None


@given("the overview page has a key the search refuses")
def page_key_refused(site):
    site.valid_keys.discard(PAGE_KEY)


@given("the search refuses every key")
def all_keys_refused(site):
    site.valid_keys.clear()


# --------------------------------------------------------------------- when

def _args(text):
    out = {}
    for part in text.split(", "):
        k, v = part.split("=", 1)
        if v in ("true", "false"):
            out[k] = v == "true"
        elif v.isdigit() and k != "postcode":
            out[k] = int(v)
        else:
            out[k] = v
    return out


@when(parsers.parse("I search with {args} expecting an error"))
def search_error(ctx, args):
    with pytest.raises(ValueError) as e:
        asyncio.run(server.search_cars(**_args(args)))
    ctx["error"] = str(e.value)


@when(parsers.re(r"I search with (?P<args>(?!.*expecting an error).+)"))
def search(ctx, args):
    kwargs = {"limit": 500} | _args(args)
    ctx["result"] = asyncio.run(server.search_cars(**kwargs))


@when(parsers.parse('I ask for car "{ref}" expecting an error'))
def ask_error(ctx, ref):
    with pytest.raises(ValueError) as e:
        asyncio.run(server.get_car(ref))
    ctx["error"] = str(e.value)


@when(parsers.re(r'I ask for car "(?P<ref>[^"]+)"$'))
def ask(ctx, site, ref):
    if ref == "79797834":
        site.fail_pages = "not found: page"
    ctx["car"] = asyncio.run(server.get_car(ref))


@when("I list the dealers expecting an error")
def list_error(ctx):
    with pytest.raises(ValueError) as e:
        asyncio.run(server.list_dealers())
    ctx["error"] = str(e.value)


@when("I list the dealers")
def list_dealers(ctx):
    ctx["result"] = asyncio.run(server.list_dealers())


@when("I list the dealers with contact details")
def list_dealers_contact(ctx):
    ctx["result"] = asyncio.run(server.list_dealers(with_contact=True))


@when(parsers.parse('I list the dealers with fuel "{fuel}"'))
def list_dealers_fuel(ctx, fuel):
    ctx["result"] = asyncio.run(server.list_dealers(fuel=fuel))


# ----------------------------------------------------------- then: search

def _cars(ctx):
    return ctx["result"]["cars"]


def _ids(ctx):
    return [c["id"] for c in _cars(ctx)]


@then(parsers.parse('the results contain "{car}" in "{city}" for {price:d} euro'))
def contains(ctx, car, city, price):
    c = next(c for c in _cars(ctx) if c["id"] == car)
    assert c["location"]["city"] == city and c["price_eur"] == price


@then(parsers.parse("every car with a distance is within {km:d} km, nearest first"))
def within(ctx, km):
    d = [c["distance_km"] for c in _cars(ctx) if c["distance_km"] is not None]
    assert d and all(x <= km for x in d) and d == sorted(d)


@then("every car is used and electric")
def used_electric(ctx):
    assert _cars(ctx) and all(c["condition"] == "used" and c["fuel"] == "Elektrisch" for c in _cars(ctx))


@then("every car is new")
def all_new(ctx):
    assert _cars(ctx) and all(c["condition"] == "new" for c in _cars(ctx))


@then(parsers.parse('the site was asked to filter "{f}"'))
def asked_filter(site, f):
    assert site.searches()[-1]["filter_by"] == f


@then(parsers.parse('the site was asked to search the text "{q}"'))
def asked_text(site, q):
    p = site.searches()[-1]
    assert p["q"] == q and p["query_by"] == "model,type,full_name" and p["num_typos"] == "0"


@then(parsers.parse('every car is a "{kind}" vehicle'))
def every_kind(ctx, kind):
    assert _cars(ctx) and all(c["vehicle_type"] == kind for c in _cars(ctx))


@then(parsers.parse('every car is a "{model}"'))
def every_model(ctx, model):
    assert all(c["model"].startswith(model) for c in _cars(ctx))


@then(parsers.parse("every car costs at most {price:d} euro, is from {year:d} or later and has at most {km:d} km"))
def filtered(ctx, price, year, km):
    assert _cars(ctx) and all(c["price_eur"] <= price and c["year"] >= year and c["km"] <= km for c in _cars(ctx))


@then(parsers.parse("{n:d} cars are found"))
def found(ctx, n):
    assert ctx["result"]["count"] == n


@then(parsers.parse("{n:d} cars are found from {pages:d} pages"))
def found_pages(ctx, n, pages):
    assert ctx["result"]["count"] == n and ctx["result"]["pages_fetched"] == pages


@then(parsers.parse("{n:d} cars are returned"))
def returned(ctx, n):
    assert len(_cars(ctx)) == n == ctx["result"]["returned"]


@then(parsers.parse('"{car}" is in the results without a distance, last'))
def central_last(ctx, car):
    assert _ids(ctx)[-1] == car and _cars(ctx)[-1]["distance_km"] is None
    assert _cars(ctx)[-1]["location"]["central_stock"]


@then(parsers.parse('"{car}" is in the results without a price'))
def in_results_no_price(ctx, car):
    c = next(c for c in _cars(ctx) if c["id"] == car)
    assert c["price_eur"] is None


@then(parsers.parse('"{car}" is in the results'))
def in_results(ctx, car):
    assert car in _ids(ctx)


@then(parsers.parse('"{car}" is not in the results'))
def not_in(ctx, car):
    assert car not in _ids(ctx)


@then("every car has a heat pump in its listing or as standard")
def every_heat_pump(ctx):
    assert _cars(ctx) and all(c["heat_pump"] in ("yes", "standard") for c in _cars(ctx))


@then(parsers.parse('every car has {flag} "{status}"'))
def every_flag(ctx, flag, status):
    assert _cars(ctx) and all(c[flag] == status for c in _cars(ctx))


@then("the cars are sorted by price, cheapest first")
def by_price(ctx):
    p = [c["price_eur"] for c in _cars(ctx)]
    assert p == sorted(p)


@then("no car has a distance")
def no_distance(ctx):
    assert all("distance_km" not in c for c in _cars(ctx))


@then(parsers.parse("the result counts {n:d} car with a fuel mismatch"))
def fuel_mismatch(ctx, n):
    assert ctx["result"]["fuel_mismatch_skipped"] == n


@then(parsers.parse('"{car}" has a fuel warning'))
def fuel_warning(ctx, car):
    c = next(c for c in _cars(ctx) if c["id"] == car)
    assert "CDI" in c["fuel_warning"]


@then("the result says it was truncated")
def truncated(ctx):
    assert "truncated" in ctx["result"]


@then(parsers.parse('the error mentions "{text}"'))
def error_mentions(ctx, text):
    assert text in ctx["error"]


@then("the stock was not searched")
def not_searched(site):
    assert site.searches() == []


# ------------------------------------------------------------- then: key

@then("the overview page was read once")
def overview_once(site):
    assert [u for u, _, _ in site.requests].count(parse.OVERVIEW_URL) == 1


@then("the search used the key from the overview page")
def used_page_key(site):
    assert set(site.keys_seen) == {PAGE_KEY}


@then("the search used the built-in key")
def used_builtin(site):
    assert set(site.keys_seen) == {parse.DEFAULT_CONFIG["apiKey"]}


@then("the search tried the page's key, then the built-in key")
def tried_both(site):
    assert site.keys_seen[:2] == [PAGE_KEY, parse.DEFAULT_CONFIG["apiKey"]]


# -------------------------------------------------------------- then: car

@then(parsers.parse('the heat pump is "{status}" from the "{source}"'))
def heat_pump_from(ctx, status, source):
    assert ctx["car"]["heat_pump"]["status"] == status and ctx["car"]["heat_pump"]["source"] == source


@then(parsers.parse('the heat pump is "{status}"'))
def heat_pump_is(ctx, status):
    assert ctx["car"]["heat_pump"]["status"] == status


@then(parsers.parse('the warranty included is "{w}" in package "{p}"'))
def warranty(ctx, w, p):
    assert ctx["car"]["warranty"]["included"] == w and ctx["car"]["warranty"]["included_package"] == p


@then(parsers.parse('the dealer is "{dealer}" at "{address}", phone "{phone}"'))
def dealer_contact(ctx, dealer, address, phone):
    loc = ctx["car"]["location"]
    assert (loc["dealer"], loc["address"], loc["phone"]) == (dealer, address, phone)


@then(parsers.parse('the availability is "{status}"'))
def availability(ctx, status):
    assert ctx["car"]["availability"]["status"] == status


@then(parsers.parse("the battery state of health is {pct:d} percent"))
def soh(ctx, pct):
    assert ctx["car"]["battery"]["state_of_health_pct"] == pct


@then(parsers.parse("the battery has {kwh:g} kWh {kind} from a model rule"))
def battery_rule(ctx, kwh, kind):
    b = ctx["car"]["battery"]
    assert (b["capacity_kwh"], b["capacity_kind"]) == (kwh, kind) and b["capacity_source"].startswith("model rule: https://")


@then("the car's page was read")
def page_read(ctx):
    assert ctx["car"]["page_read"] is True


@then("the car's page was not read")
def page_not_read(ctx):
    assert ctx["car"]["page_read"] is False


@then("the car is in central stock")
def central(ctx):
    assert ctx["car"]["location"]["central_stock"] and "address" not in ctx["car"]["location"]


@then(parsers.parse('the warranty note mentions "{text}"'))
def warranty_note(ctx, text):
    assert text in ctx["car"]["warranty"]["note"]


@then(parsers.parse('the page note mentions "{text}"'))
def page_note(ctx, text):
    assert text in ctx["car"]["page_note"]


# ---------------------------------------------------------- then: dealers

@then(parsers.parse('"{name}" has {n:d} cars, {used:d} used and {ev:d} electric'))
def dealer_counts(ctx, name, n, used, ev):
    d = next(d for d in ctx["result"]["dealers"] if d["dealer"] == name)
    assert (d["cars"], d["used"], d["electric"]) == (n, used, ev)


@then("the dealers are sorted by number of cars")
def dealers_sorted(ctx):
    n = [d["cars"] for d in ctx["result"]["dealers"]]
    assert n == sorted(n, reverse=True)


@then("the central stock is listed without coordinates")
def central_listed(ctx):
    d = next(d for d in ctx["result"]["dealers"] if d["central_stock"])
    assert "lat" not in d


@then("every dealer has only electric cars")
def only_ev(ctx):
    assert all(d["cars"] == d["electric"] for d in ctx["result"]["dealers"])


def _dealer(ctx, name):
    return next(d for d in ctx["result"]["dealers"] if d["dealer"] == name)


def _page_requests(site):
    return [u for u, _, _ in site.requests if "/p/" in u]


@then(parsers.parse('"{name}" is at "{address}", phone "{phone}"'))
def dealer_at(ctx, name, address, phone):
    d = _dealer(ctx, name)
    assert (d["address"], d["phone"]) == (address, phone) and d["lat"] and d["postcode"] == address.split(", ")[-1][:4]


@then(parsers.parse('"{name}" has a contact note'))
def dealer_note(ctx, name):
    d = _dealer(ctx, name)
    assert "address" not in d and "could not be read" in d["contact_note"]


@then("no car page was read for the central stock")
def no_central_page(site):
    assert not any("/p/37368508/" in u for u in _page_requests(site))


@then(parsers.parse("at most {n:d} car pages were read for one site"))
def at_most_pages(site, n):
    lier = [u for u in _page_requests(site) if u.split("/p/")[1].split("/")[0] in ("34707406", "76843645", "10183020")]
    assert 0 < len(lier) <= n


@then("no car page was read")
def no_pages(site):
    assert _page_requests(site) == []
