import asyncio
import json
import logging

import pytest
from mcp import Client

from hedin_mcp import server
from tests.fakesite import FakeSite, saved_stock


@pytest.fixture
def site(monkeypatch):
    s = FakeSite(saved_stock())
    monkeypatch.setattr(server, "fetcher", s)
    return s


def test_tools_are_listed_read_only_over_mcp(site):
    async def go():
        async with Client(server.server) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            res = await client.call_tool("search_cars", {"fuel": "elektrisch", "postcode": "2800", "radius_km": 50})
            return tools, json.loads(res.content[0].text)

    tools, data = asyncio.run(go())
    assert set(tools) == {"search_cars", "get_car", "list_dealers"}
    for t in tools.values():
        assert t.annotations.read_only_hint is True and t.annotations.destructive_hint is False
    assert data["count"] > 0 and data["origin"]["postcode"] == "2800"


def test_an_empty_next_page_ends_the_read(site, monkeypatch):
    real = site.get_text

    async def lying(url, params=None, headers=None, ttl=None):
        text = await real(url, params, headers, ttl)
        if url.endswith("/documents/search"):
            data = json.loads(text)
            data["found"] = 1000  # claims more than it has
            text = json.dumps(data)
        return text

    monkeypatch.setattr(site, "get_text", lying)
    res = asyncio.run(server.search_cars(condition="all"))
    assert res["pages_fetched"] == 2 and "truncated" in res


def test_a_car_without_a_site_url_skips_the_page(site):
    site.docs[0]["url"] = "https://evil.example/p/96005594/x"
    car = asyncio.run(server.get_car("96005594"))
    assert car["page_read"] is False and car["url"] is None
    assert not any("evil" in u for u, _, _ in site.requests)


@pytest.mark.parametrize("model,doc,match", [
    ("EQA", {"brand": "Mercedes-Benz", "model": "EQA", "type": "250 AMG"}, True),
    ("eqa 250", {"brand": "Mercedes-Benz", "model": "EQA", "type": "250 AMG | Trekhaak"}, True),
    ("Mercedes EQB", {"brand": "Mercedes-Benz", "model": "EQB", "type": "250"}, True),
    ("EQA trekhaak", {"brand": "Mercedes-Benz", "model": "EQA", "type": "250 | Trekhaak"}, False),
    ("#1", {"brand": "Smart", "model": "#3 Pro", "type": ""}, False),
])
def test_model_matching(model, doc, match):
    assert server.model_matches(model, doc) is match


def test_car_codes():
    assert server.car_code(" 96005594 ") == "96005594"
    assert server.car_code("https://www.hedinautomotive.be/nl/nl/occasion/p/48683674/xpeng-g6") == "48683674"
    with pytest.raises(ValueError):
        server.car_code("")


def test_main_runs_stdio_server_and_quiets_httpx(monkeypatch):
    ran = []
    monkeypatch.setattr(server.server, "run", lambda: ran.append(True))
    server.main()
    assert ran == [True]
    assert logging.getLogger("httpx").level == logging.WARNING


class Pages:
    def __init__(self, *pages):
        self.pages = list(pages)
        self.urls = []

    async def get_text(self, url, params=None, headers=None, ttl=None):
        self.urls.append(url)
        return self.pages.pop(0)


LOC = '<div id="vehicle-location"><span class="h5">Locatie</span><p class="mb-1">X</p><p class="mb-3">{}</p></div>'


def test_site_contact_skips_pages_without_a_location(monkeypatch):
    p = Pages("<html></html>", LOC.format("Straat 1, 2500 Lier"))
    monkeypatch.setattr(server, "fetcher", p)
    c = asyncio.run(server.site_contact(["https://www.hedinautomotive.be/a", "https://www.hedinautomotive.be/b"]))
    assert c["address"] == "Straat 1, 2500 Lier" and c["lat"] and len(p.urls) == 2


def test_site_contact_without_a_known_postcode(monkeypatch):
    monkeypatch.setattr(server, "fetcher", Pages(LOC.format("Ergens"), "<html></html>"))
    c = asyncio.run(server.site_contact(["https://www.hedinautomotive.be/a"]))
    assert c == {"address": "Ergens"}
    c = asyncio.run(server.site_contact(["https://www.hedinautomotive.be/b"]))
    assert "has no location" in c["contact_note"]
    assert "no car page" in asyncio.run(server.site_contact([]))["contact_note"]
