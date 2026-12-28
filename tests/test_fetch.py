import asyncio
import json
import os

import httpx
import pytest

from hedin_mcp import fetch
from hedin_mcp.fetch import Fetcher, FetchError

B = "https://h.example"


def make(handler):
    return Fetcher(transport=httpx.MockTransport(handler))


@pytest.fixture
def sleeps(monkeypatch):
    waited = []
    real_sleep = asyncio.sleep

    async def fake_sleep(s):
        waited.append(s)
        await real_sleep(0)  # still yield, so concurrent callers interleave

    monkeypatch.setattr(fetch.asyncio, "sleep", fake_sleep)
    return waited


def test_caches_and_throttles(sleeps):
    hits = []

    def handler(req):
        hits.append(str(req.url))
        return httpx.Response(200, text=f"page {req.url.params.get('page')}")

    f = make(handler)

    async def go():
        a = await f.get_text(B + "/x", {"page": "1"})
        b = await f.get_text(B + "/x", {"page": "1"})
        c = await f.get_text(B + "/x", {"page": "2"})
        return a, b, c

    assert asyncio.run(go()) == ("page 1", "page 1", "page 2")
    assert len(hits) == 2
    assert hits[0].startswith("https://h.example/x?")
    assert len(sleeps) == 1 and 0 < sleeps[0] <= fetch.MIN_INTERVAL_S


def test_sends_browser_headers(sleeps):
    seen = {}

    def handler(req):
        seen.update(req.headers)
        return httpx.Response(200, text="ok")

    asyncio.run(make(handler).get_text(B + "/"))
    assert "Mozilla" in seen["user-agent"] and seen["accept-language"].startswith("nl-BE")


def test_cache_hit_inside_lock(sleeps):
    """Two concurrent callers for the same URL cause one request."""
    hits = []

    def handler(req):
        hits.append(1)
        return httpx.Response(200, text="x")

    f = make(handler)

    async def go():
        await f.get_text(B + "/warm")  # makes the next request wait for the throttle
        return await asyncio.gather(f.get_text(B + "/same"), f.get_text(B + "/same"))

    assert asyncio.run(go()) == ["x", "x"]
    assert len(hits) == 2


def test_cache_expires(monkeypatch, sleeps):
    hits = []

    def handler(req):
        hits.append(1)
        return httpx.Response(200, text="x")

    f = make(handler)
    asyncio.run(f.get_text(B + "/a"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    asyncio.run(f.get_text(B + "/a"))
    assert len(hits) == 2


def test_cache_evicts_oldest(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_CACHE_ENTRIES", 2)
    f = make(lambda req: httpx.Response(200, text=req.url.path))

    async def go():
        for p in ("/1", "/2", "/3"):
            await f.get_text(B + p)

    asyncio.run(go())
    assert len(f._cache) == 2 and not any(k.endswith("/1") for k in f._cache)


@pytest.mark.parametrize(
    "status,match",
    [(404, "not found"), (410, "not found"), (401, "rotated its key"), (403, "rate-limiting"), (429, "rate-limiting"), (500, "HTTP 500")],
)
def test_http_errors(status, match, sleeps):
    with pytest.raises(FetchError, match=match):
        asyncio.run(make(lambda req: httpx.Response(status)).get_text(B + "/e"))


def test_too_large(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_BYTES", 3)
    with pytest.raises(FetchError, match="too large"):
        asyncio.run(make(lambda req: httpx.Response(200, text="abcdef")).get_text(B + "/big"))


def test_too_large_by_content_length(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_BYTES", 3)
    resp = lambda req: httpx.Response(200, headers={"content-length": "999"}, content=b"ab")
    with pytest.raises(FetchError, match="too large"):
        asyncio.run(make(resp).get_text(B + "/big"))


def test_too_large_while_streaming(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_BYTES", 3)

    async def chunks():
        for c in (b"ab", b"cd", b"ef"):
            yield c

    with pytest.raises(FetchError, match="too large"):
        asyncio.run(make(lambda req: httpx.Response(200, content=chunks())).get_text(B + "/big"))


def test_decodes_with_the_declared_charset(sleeps):
    resp = lambda req: httpx.Response(200, headers={"content-type": "text/html; charset=latin-1"}, content="é".encode("latin-1"))
    assert asyncio.run(make(resp).get_text(B + "/l")) == "é"


def test_network_error(sleeps):
    def handler(req):
        raise httpx.ConnectError("boom")

    with pytest.raises(FetchError, match="network error"):
        asyncio.run(make(handler).get_text(B + "/n"))


# ---------------------------------------------------------------- disk cache

def counting(text="page"):
    hits = []

    def handler(req):
        hits.append(1)
        return httpx.Response(200, text=text)

    return hits, handler


def test_disk_cache_survives_a_new_process(isolated_cache, sleeps):
    hits, handler = counting("hello")
    assert asyncio.run(make(handler).get_text(B + "/p")) == "hello"
    # a new Fetcher (a new MCP session) reads from disk
    assert asyncio.run(make(handler).get_text(B + "/p")) == "hello"
    assert len(hits) == 1
    assert list(isolated_cache.glob("*.json"))


def test_disk_cache_expires(monkeypatch, sleeps):
    hits, handler = counting()
    asyncio.run(make(handler).get_text(B + "/p"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    asyncio.run(make(handler).get_text(B + "/p"))
    assert len(hits) == 2


@pytest.mark.parametrize("status", [429, 403, 500])
def test_stale_copy_is_used_when_the_site_fails(monkeypatch, status, sleeps):
    asyncio.run(make(lambda req: httpx.Response(200, text="old")).get_text(B + "/p"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    assert asyncio.run(make(lambda req: httpx.Response(status)).get_text(B + "/p")) == "old"


def test_stale_copy_is_used_on_network_error(monkeypatch, sleeps):
    asyncio.run(make(lambda req: httpx.Response(200, text="old")).get_text(B + "/p"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)

    def down(req):
        raise httpx.ConnectError("down")

    assert asyncio.run(make(down).get_text(B + "/p")) == "old"


def test_too_old_stale_copy_is_not_used(monkeypatch, sleeps):
    asyncio.run(make(lambda req: httpx.Response(200, text="old")).get_text(B + "/p"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    monkeypatch.setattr(fetch, "STALE_MAX_S", -1)
    with pytest.raises(FetchError, match="HTTP 500"):
        asyncio.run(make(lambda req: httpx.Response(500)).get_text(B + "/p"))


def test_sold_car_is_not_served_from_stale_cache(monkeypatch, sleeps):
    asyncio.run(make(lambda req: httpx.Response(200, text="old")).get_text(B + "/car"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    with pytest.raises(FetchError, match="not found"):
        asyncio.run(make(lambda req: httpx.Response(404)).get_text(B + "/car"))


def test_corrupt_or_foreign_cache_files_are_ignored(isolated_cache, sleeps):
    f = make(lambda req: httpx.Response(200, text="x"))
    key = str(httpx.URL(B + "/p"))
    path = f.disk._path(key)
    isolated_cache.mkdir(parents=True, exist_ok=True)
    for content in ("not json", '["list"]', '{"key": "other", "t": 1, "text": "x"}',
                    json.dumps({"key": key, "t": "yesterday", "text": "x"}),
                    json.dumps({"key": key, "t": 1, "text": 5})):
        path.write_text(content)
        assert f.disk.get(key) is None


def test_unwritable_cache_dir_is_not_an_error(tmp_path, sleeps):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    f = Fetcher(transport=httpx.MockTransport(lambda req: httpx.Response(200, text="ok")), cache_dir=blocker / "sub")
    assert asyncio.run(f.get_text(B + "/p")) == "ok"


def test_prune_removes_old_files(isolated_cache, monkeypatch):
    isolated_cache.mkdir(parents=True)
    old = isolated_cache / "old.json"
    new = isolated_cache / "new.json"
    old.write_text("{}")
    new.write_text("{}")
    os.utime(old, (1, 1))
    Fetcher()
    assert not old.exists() and new.exists()


def test_prune_ignores_files_it_cannot_remove(isolated_cache, monkeypatch):
    isolated_cache.mkdir(parents=True)
    old = isolated_cache / "a.json"
    old.write_text("{}")
    os.utime(old, (1, 1))

    def locked(self, *a, **k):
        raise PermissionError

    monkeypatch.setattr(fetch.Path, "unlink", locked)
    fetch.DiskCache(isolated_cache).prune(1, 10)
    assert old.exists()


@pytest.mark.parametrize("value", ["", "off", "0", "none", "OFF"])
def test_cache_can_be_disabled(monkeypatch, value, sleeps):
    monkeypatch.setenv("HEDIN_CACHE_DIR", value)
    f = make(lambda req: httpx.Response(200, text="memory only"))
    assert f.disk is None
    assert asyncio.run(f.get_text(B + "/p")) == "memory only"


def test_default_cache_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("HEDIN_CACHE_DIR")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert fetch.default_cache_dir() == tmp_path / "hedin-mcp"
    monkeypatch.delenv("XDG_CACHE_HOME")
    assert fetch.default_cache_dir() == fetch.Path.home() / ".cache" / "hedin-mcp"


def test_refuses_plain_http(sleeps):
    with pytest.raises(FetchError, match="non-https"):
        asyncio.run(make(lambda req: httpx.Response(200)).get_text("http://h.example/p"))


def test_headers_are_sent_but_not_cached_per_value(sleeps):
    seen = []

    def handler(req):
        seen.append(req.headers.get("x-key"))
        return httpx.Response(200, text="ok")

    f = make(handler)

    async def go():
        await f.get_text(B + "/s", {"q": "1"}, headers={"X-Key": "a"})
        await f.get_text(B + "/s", {"q": "1"}, headers={"X-Key": "b"})

    asyncio.run(go())
    assert seen == ["a"]
    assert not any("a" == k for k in f._cache)


def test_custom_ttl(monkeypatch, sleeps):
    hits, handler = counting()
    f = make(handler)
    asyncio.run(f.get_text(B + "/t", ttl=10_000))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    asyncio.run(f.get_text(B + "/t", ttl=10_000))
    asyncio.run(f.get_text(B + "/t"))
    assert len(hits) == 2


# ------------------------------------------------------------------ retries

def flaky(*responses):
    hits = []

    def handler(req):
        r = responses[len(hits)]
        hits.append(1)
        if isinstance(r, Exception):
            raise r
        return r

    return hits, handler


def test_a_network_error_is_retried_once(sleeps):
    hits, handler = flaky(httpx.ReadError(""), httpx.Response(200, text="ok"))
    assert asyncio.run(make(handler).get_text(B + "/r")) == "ok"
    assert len(hits) == 2 and fetch.RETRY_WAIT_S in sleeps


def test_a_server_error_is_retried_once(sleeps):
    hits, handler = flaky(httpx.Response(503), httpx.Response(200, text="ok"))
    assert asyncio.run(make(handler).get_text(B + "/r")) == "ok"
    assert len(hits) == 2


def test_a_second_failure_is_an_error(sleeps):
    hits, handler = flaky(httpx.Response(502), httpx.Response(502))
    with pytest.raises(FetchError, match="HTTP 502"):
        asyncio.run(make(handler).get_text(B + "/r"))
    assert len(hits) == 2


@pytest.mark.parametrize("status", [404, 401, 403, 418, 429])
def test_client_errors_are_not_retried(status, sleeps):
    hits, handler = flaky(httpx.Response(status), httpx.Response(200))
    with pytest.raises(FetchError):
        asyncio.run(make(handler).get_text(B + "/r"))
    assert len(hits) == 1


def test_network_error_message_names_the_error_type(sleeps):
    hits, handler = flaky(httpx.ReadError(""), httpx.ReadError(""))
    with pytest.raises(FetchError, match="ReadError"):
        asyncio.run(make(handler).get_text(B + "/r"))
