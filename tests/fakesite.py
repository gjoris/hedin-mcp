"""A fake Hedin site for behaviour tests.

It serves the overview page (with the Typesense config), the Typesense search
endpoint over a list of saved stock records (applying the filter clauses the
server sends), and saved car pages by car code.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from hedin_mcp import parse
from hedin_mcp.fetch import FetchError

FIX = Path(__file__).parent / "fixtures"
PAGES = {
    "96005594": "detail_eqb_sint_niklaas.html",
    "48683674": "detail_xpeng_g6_maldegem.html",
    "37368508": "detail_gla_central_stock.html",
}


def saved_stock() -> list[dict[str, Any]]:
    return json.loads((FIX / "stock.json").read_text("utf-8"))


def clone(doc: dict[str, Any], code: str, **changes: Any) -> dict[str, Any]:
    d = copy.deepcopy(doc)
    d["code"] = code
    d["url"] = d["url"].replace(f"/p/{doc['code']}/", f"/p/{code}/")
    for path, value in changes.items():
        keys = path.split("__")
        t = d
        for k in keys[:-1]:
            t = t.setdefault(k, {})
        t[keys[-1]] = value
    return d


def _get(doc: dict[str, Any], field: str) -> Any:
    v: Any = doc
    for k in field.split("."):
        v = v.get(k) if isinstance(v, dict) else None
    return v


def matches(doc: dict[str, Any], filter_by: str) -> bool:
    for clause in filter(None, (c.strip() for c in filter_by.split("&&"))):
        m = re.fullmatch(r"([\w.]+):(:?=|>=|<=)\s*(\[[^\]]*\]|`[^`]*`|\S+)", clause)
        assert m, f"fake site cannot parse clause {clause!r}"
        field, op, raw = m.groups()
        value = raw.strip("`")
        have = _get(doc, field)
        if raw.startswith("["):
            options = [v.strip().strip("`").lower() for v in raw[1:-1].split(",")]
            if str(have).lower() not in options:
                return False
        elif op == "=" or op == ":=":
            if str(have).lower() != value.lower():
                return False
        elif op == ">=" and not (have is not None and have >= int(value)):
            return False
        elif op == "<=" and not (have is not None and have <= int(value)):
            return False
    return True


def text_matches(doc: dict[str, Any], q: str, query_by: str) -> bool:
    hay = " ".join(str(_get(doc, f) or "") for f in query_by.split(",")).lower()
    return any(tok in hay for tok in q.lower().split())


class FakeSite:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self.docs = docs
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []
        self.fail_search: str | None = None
        self.fail_pages: str | None = None
        self.overview: str | None = (FIX / "used_overview.html").read_text("utf-8")
        self.keys_seen: list[str] = []
        self.valid_keys = {parse.DEFAULT_CONFIG["apiKey"]}

    def searches(self) -> list[dict[str, str]]:
        return [p for u, p, _ in self.requests if u.endswith("/documents/search")]

    async def get_text(self, url: str, params: dict[str, str] | None = None,
                       headers: dict[str, str] | None = None, ttl: float | None = None) -> str:
        params = dict(params or {})
        headers = dict(headers or {})
        self.requests.append((url, params, headers))
        if url == parse.OVERVIEW_URL:
            if self.overview is None:
                raise FetchError("HTTP 500 for overview")
            return self.overview
        if url.endswith("/documents/search"):
            key = headers.get("X-TYPESENSE-API-KEY", "")
            self.keys_seen.append(key)
            if self.fail_search:
                raise FetchError(self.fail_search)
            if key not in self.valid_keys:
                raise FetchError(f"HTTP 401 for {url}: the site is rate-limiting, blocking or rotated its key")
            hits = [d for d in self.docs if matches(d, params.get("filter_by", ""))]
            if params.get("q", "*") != "*":
                hits = [d for d in hits if text_matches(d, params["q"], params["query_by"])]
            per, page = int(params["per_page"]), int(params["page"])
            chunk = hits[(page - 1) * per : page * per]
            return json.dumps({"found": len(hits), "hits": [{"document": d} for d in chunk]})
        m = re.search(r"/p/(\d+)/", url)
        if m:
            if self.fail_pages:
                raise FetchError(self.fail_pages)
            name = PAGES.get(m.group(1))
            if name is None:
                raise FetchError(f"not found: {url}")
            return (FIX / name).read_text("utf-8")
        raise AssertionError(f"unexpected URL {url}")
