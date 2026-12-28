"""Polite HTTP access: one request at a time, >=1 s apart, cached in memory and on disk.

Everything downloaded here is untrusted data. It is only parsed as JSON or
HTML text, never executed. The disk cache stores the same text and reads it
back as text.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from pathlib import Path

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
MIN_INTERVAL_S = max(1.0, float(os.environ.get("HEDIN_MIN_INTERVAL_S", "1.0")))
CACHE_TTL_S = float(os.environ.get("HEDIN_CACHE_TTL_S", "900"))
# How old a cached response may be when the site fails (network error, 403/429, 5xx).
STALE_MAX_S = float(os.environ.get("HEDIN_STALE_MAX_S", "86400"))
RETRY_WAIT_S = 2.0  # one retry after a network error or a 5xx
MAX_BYTES = 15 * 1024 * 1024  # a detail page is ~0.5 MB, a 250-car search ~2 MB
MAX_CACHE_ENTRIES = 300

_DEFAULT = object()


class FetchError(RuntimeError):
    pass


class _Transient(Exception):
    """A failure worth one retry (network error or 5xx)."""


def default_cache_dir() -> Path | None:
    """HEDIN_CACHE_DIR (empty or "off" disables), else $XDG_CACHE_HOME or ~/.cache, + /hedin-mcp."""
    env = os.environ.get("HEDIN_CACHE_DIR")
    if env is not None:
        return None if env.strip().lower() in ("", "off", "0", "none") else Path(env).expanduser()
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "hedin-mcp"


class DiskCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        return self.root / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def get(self, key: str) -> tuple[float, str] | None:
        try:
            data = json.loads(self._path(key).read_text("utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or data.get("key") != key or not isinstance(data.get("text"), str):
            return None
        t = data.get("t")
        return (float(t), data["text"]) if isinstance(t, (int, float)) else None

    def put(self, key: str, text: str, now: float) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            path = self._path(key)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"key": key, "t": now, "text": text}), "utf-8")
            tmp.replace(path)
        except OSError:
            pass  # a cache that cannot be written is not an error

    def prune(self, max_age_s: float, now: float) -> None:
        for f in self.root.glob("*.json"):  # a missing directory yields nothing
            try:
                if now - f.stat().st_mtime > max_age_s:
                    f.unlink()
            except OSError:
                pass


class Fetcher:
    """GETs absolute https URLs. Headers are sent but are not part of the cache key."""

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        cache_dir: Path | str | None | object = _DEFAULT,
    ) -> None:
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._cache: dict[str, tuple[float, str]] = {}
        root = default_cache_dir() if cache_dir is _DEFAULT else cache_dir
        self.disk = DiskCache(Path(root)) if root else None  # type: ignore[arg-type]
        if self.disk:
            self.disk.prune(STALE_MAX_S, time.time())

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers={"User-Agent": USER_AGENT, "Accept-Language": "nl-BE,nl;q=0.9"},
                timeout=httpx.Timeout(60.0, connect=15.0),
                follow_redirects=True,
                transport=self._transport,
            )
        return self._client

    def _lookup(self, key: str) -> tuple[float, str] | None:
        hit = self._cache.get(key)
        if hit is None and self.disk:
            hit = self.disk.get(key)
            if hit:
                self._remember(key, hit)
        return hit

    def _fresh(self, key: str, ttl: float) -> str | None:
        hit = self._lookup(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        return None

    def _remember(self, key: str, hit: tuple[float, str]) -> None:
        if key not in self._cache and len(self._cache) >= MAX_CACHE_ENTRIES:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = hit

    async def get_text(
        self,
        url: str,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        ttl: float | None = None,
    ) -> str:
        full = httpx.URL(url, params=params or {})
        if full.scheme != "https":
            raise FetchError(f"refusing non-https URL {url}")
        key = str(full)
        ttl = CACHE_TTL_S if ttl is None else ttl
        if (hit := self._fresh(key, ttl)) is not None:
            return hit
        async with self._lock:
            if (hit := self._fresh(key, ttl)) is not None:
                return hit
            try:
                text = await self._download(full, key, headers or {})
            except FetchError as e:
                stale = None if str(e).startswith("not found") else self._lookup(key)
                if stale and time.time() - stale[0] < STALE_MAX_S:
                    return stale[1]
                raise
            now = time.time()
            self._remember(key, (now, text))
            if self.disk:
                self.disk.put(key, text, now)
            return text

    async def _download(self, url: httpx.URL, key: str, headers: dict[str, str]) -> str:
        try:
            return await self._download_once(url, key, headers)
        except _Transient:
            await asyncio.sleep(RETRY_WAIT_S)
        try:
            return await self._download_once(url, key, headers)
        except _Transient as e:
            raise FetchError(str(e)) from None

    async def _download_once(self, url: httpx.URL, key: str, headers: dict[str, str]) -> str:
        wait = MIN_INTERVAL_S - (time.monotonic() - self._last)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            async with self._get_client().stream("GET", url, headers=headers) as resp:
                status = resp.status_code
                body = bytearray()
                if status == 200:
                    declared = resp.headers.get("content-length", "")
                    if declared.isdigit() and int(declared) > MAX_BYTES:
                        raise FetchError(f"response too large for {key}")
                    async for chunk in resp.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise FetchError(f"response too large for {key}")
                    encoding = resp.encoding or "utf-8"
        except httpx.HTTPError as e:
            raise _Transient(f"network error for {key}: {type(e).__name__} {e}".rstrip()) from None
        finally:
            self._last = time.monotonic()
        if status in (404, 410):
            raise FetchError(f"not found: {key}")
        if status in (401, 403, 429):
            raise FetchError(f"HTTP {status} for {key}: the site is rate-limiting, blocking or rotated its key")
        if status >= 500:
            raise _Transient(f"HTTP {status} for {key}")
        if status != 200:
            raise FetchError(f"HTTP {status} for {key}")
        return bytes(body).decode(encoding, errors="replace")
