"""Turn Hedin stock records and detail pages into plain dicts.

All input is untrusted text from a third-party site. It is only matched with
regular expressions and decoded as JSON, never executed or rendered.
"""

from __future__ import annotations

import html
import json
import re
from datetime import datetime
from typing import Any

from . import geo, models
from .util import norm

SITE = "https://www.hedinautomotive.be"
OVERVIEW_URL = SITE + "/nl/tweedehandswagens"
CENTRAL_STOCK = "op afroep beschikbaar"

# The site's own public, search-only Typesense key (it is in every page). It is
# re-read from the overview page; this copy is the fallback.
DEFAULT_CONFIG: dict[str, Any] = {
    "host": "zvearljk26ysf5php-1.a2.typesense.net",
    "port": 443,
    "protocol": "https",
    "apiKey": "x8Xzk9RBoWNWsOslJCNSAIF9hUVBoSrU",
    "collections": {"vehicles": "hedinautomotive_nl_vehicles_be"},
}

TITLE_LIMIT = 250
STATES = {"Occasion": "used", "Nieuw": "new"}
VEHICLE_TYPES = {"Auto": "car", "Bedrijf": "commercial", "Vrachtwagen": "commercial"}


# ----------------------------------------------------------------- helpers

def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _int(v: Any) -> int | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    m = re.search(r"-?\d[\d.]*", str(v or ""))
    return int(m.group(0).replace(".", "")) if m else None


def _positive(v: Any) -> int | None:
    n = _int(v)
    return n if n and n > 0 else None


def _date(v: Any) -> str | None:
    if isinstance(v, dict):
        v = v.get("date")
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(v or ""))
    return m.group(1) if m else None


def _attrs(doc: dict[str, Any]) -> dict[str, Any]:
    a = doc.get("attributes")
    return a if isinstance(a, dict) else {}


def _strings(v: Any) -> list[str]:
    return [str(x) for x in v if isinstance(x, (str, int, float))] if isinstance(v, list) else []


def title_tags(doc: dict[str, Any]) -> list[str]:
    """The " | "-separated highlights the dealer added to the title."""
    version = str(doc.get("type") or "")
    raw = f"{version} | {_attrs(doc).get('toevoeging') or ''}"
    parts = [p.strip() for p in raw.split("|")]
    tags = list(dict.fromkeys(p for p in parts[1:] if p))
    # the site cuts the version text at 255 characters, mid-word
    if tags and len(version) >= TITLE_LIMIT and not version.rstrip().endswith("|"):
        tags[-1] += "…"
    return tags


# ---------------------------------------------------------- overview config

def parse_config(page: str) -> dict[str, Any] | None:
    """The Typesense settings in the overview page's data-typesense-config attribute."""
    m = re.search(r'data-typesense-config="([^"]+)"', page)
    if not m:
        return None
    try:
        cfg = json.loads(html.unescape(m.group(1)))
    except ValueError:
        return None
    if not isinstance(cfg, dict):
        return None
    host, key = cfg.get("host"), cfg.get("apiKey")
    coll = (cfg.get("collections") or {}).get("vehicles") if isinstance(cfg.get("collections"), dict) else None
    ok = all(isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9._-]+", x) for x in (host, key, coll))
    if not ok or not str(host).endswith(".typesense.net"):
        return None
    return {"host": host, "apiKey": key, "collections": {"vehicles": coll}}


# ------------------------------------------------------------------ search

def parse_search(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except ValueError:
        raise ValueError("the stock search returned no JSON") from None
    if not isinstance(data, dict) or not isinstance(data.get("hits"), list):
        raise ValueError("the stock search returned an unexpected structure")
    docs = [h["document"] for h in data["hits"] if isinstance(h, dict) and isinstance(h.get("document"), dict)]
    return {"found": _int(data.get("found")) or 0, "docs": docs}


# ------------------------------------------------------------- equipment

_HP_WORDS = r"(?:warmtepomp|heat[\s-]?pump|w[äa]rmepumpe|pompe\s+[àa]\s+chaleur)"
_HP_RE = re.compile(_HP_WORDS, re.I)
_HP_NEG = re.compile(r"\b(?:zonder|geen|sans|ohne|without|no)\s+(?:\S+\s+){0,2}?" + _HP_WORDS, re.I)

_TOW_WORDS = r"(?:trekhaak|aanhangwagenkoppeling|anh[äa]ngerkupplung|tow\s?(?:bar|hitch)|towbar|crochet\s+d.attelage|attelage)"
_TOW_RE = re.compile(_TOW_WORDS, re.I)
_TOW_NEG = re.compile(r"\b(?:zonder|geen|sans|ohne|without|no)\s+(?:\S+\s+){0,2}?" + _TOW_WORDS, re.I)
_TOW_PREP = re.compile(r"voorbereid|voorbereiding|preparation|prepared|pr[ée]paration|vorbereitung|prep\b", re.I)
_TOW_ACC = re.compile(r"accessoire|accessory|zubeh[öo]r|afneembaar.*los|los\s+geleverd", re.I)

_CAM_RE = re.compile(
    r"360\s*°?\s*-?\s*(?:graden\s*)?camera|camera\s*360|360\s*parking\s*camera|parking\s+assist\s+360|"
    r"rondomzicht|surround\s+view\s+(?:camera|monitor)|around\s+view|panoramic\s+view\s+monitor|"
    r"360\s*°?\s*(?:view|zicht|kijk)",
    re.I,
)
_CAM_PREP = re.compile(r"preparation\s*-\s*surround\s+view|voorbereiding\s+.*360", re.I)


def _sources(doc: dict[str, Any]) -> list[tuple[str, str]]:
    out = [("title highlight", t) for t in title_tags(doc)]
    out += [("site feature list", t) for t in _strings(_attrs(doc).get("normalized_accessories"))]
    out += [("options list", t) for t in _strings(doc.get("options"))]
    return out


def _flag(status: str, present: bool | None, source: str | None = None, text: str | None = None, note: str | None = None) -> dict[str, Any]:
    f: dict[str, Any] = {"present": present, "status": status}
    if source:
        f["source"] = source
    if text:
        f["text"] = text
    if note:
        f["note"] = note
    return f


def heat_pump(doc: dict[str, Any]) -> dict[str, Any]:
    for source, t in _sources(doc):
        if _HP_NEG.search(t):
            return _flag("no", False, source, t)
        if _HP_RE.search(t):
            return _flag("yes", True, source, t)
    if str(doc.get("fuel")).lower() != "elektrisch":
        return _flag("not mentioned", None)
    rule = models.heat_pump_rule(doc)
    if rule and rule.status == "standard":
        return _flag("standard", True, "model rule: " + rule.source,
                     note="not in the options list, but standard on this model and year")
    if rule:
        return _flag("not fitted", False, "model rule: " + rule.source,
                     note="this trim has no heat pump as standard; ask the dealer whether one was added")
    return _flag("not mentioned", None, note="not in the dealer's options list; ask the dealer")


def tow_hitch(doc: dict[str, Any]) -> dict[str, Any]:
    prepared: tuple[str, str] | None = None
    for source, t in _sources(doc):
        if not _TOW_RE.search(t):
            continue
        if _TOW_NEG.search(t):
            return _flag("no", False, source, t)
        if _TOW_PREP.search(t):
            prepared = prepared or (source, t)
            continue
        if _TOW_ACC.search(t):
            return _flag("accessory", True, source, t, "listed as an accessory: check that it is fitted")
        return _flag("fitted", True, source, t)
    if prepared:
        return _flag("prepared", False, prepared[0], prepared[1], "pre-wired only; the hitch itself is not fitted")
    return _flag("not mentioned", None)


def camera_360(doc: dict[str, Any]) -> dict[str, Any]:
    prepared: tuple[str, str] | None = None
    for source, t in _sources(doc):
        if _CAM_PREP.search(t):
            prepared = prepared or (source, t)
            continue
        if _CAM_RE.search(t) and "guard 360" not in t.lower() and "gear 360" not in t.lower():
            return _flag("yes", True, source, t)
    if prepared:
        return _flag("prepared", None, prepared[0], prepared[1], "only the factory preparation is listed; ask whether the cameras are fitted")
    return _flag("not mentioned", None)


# ------------------------------------------------------------------ battery

_KWH = re.compile(r"(\d{2,3}(?:[.,]\d)?)\s*-?\s*kwh", re.I)


def battery(doc: dict[str, Any]) -> dict[str, Any]:
    a = _attrs(doc)
    kwh, source = None, None
    for src, t in [("title", str(doc.get("full_name") or ""))] + [("options list", t) for t in _strings(doc.get("options"))]:
        m = _KWH.search(t)
        if m:
            v = float(m.group(1).replace(",", "."))
            if 10 <= v <= 200:
                kwh, source = (int(v) if v.is_integer() else v), src
                break
    kind = None
    if kwh is None and str(doc.get("fuel")).lower() == "elektrisch":
        rule = models.battery_rule(doc)
        if rule:
            kwh, kind, source = rule.kwh, rule.kind, "model rule: " + rule.source
    out: dict[str, Any] = {
        "capacity_kwh": kwh,
        "state_of_health_pct": _positive(a.get("accu_conditie")),
        "wltp_range_km": _positive(a.get("actieradius_elektrisch")),
        "fast_charging": {"Ja": True, "Nee": False}.get(str(a.get("geschikt_voor_snelladen"))),
        "charge_power_kw": _positive(a.get("accu_laadvermogen")),
    }
    if kind:
        out["capacity_kind"] = kind
    if source:
        out["capacity_source"] = source
    return out


# ---------------------------------------------------------------- summaries

def location(doc: dict[str, Any]) -> dict[str, Any]:
    a = _attrs(doc)
    city = str(a.get("plaatsnaam") or "").strip() or None
    central = city is not None and city.lower() == CENTRAL_STOCK
    hit = None if central else geo.place(city)
    out: dict[str, Any] = {
        "dealer": str(a.get("vestiging") or "").strip() or None,
        "city": None if central else city,
        "central_stock": central,
    }
    if central:
        out["note"] = "central stock ('op afroep beschikbaar'): delivered to a Hedin site of your choice"
    if hit:
        out["postcode"], out["lat"], out["lon"] = hit[0], hit[2], hit[3]
    return out


def reservation(doc: dict[str, Any]) -> dict[str, Any]:
    a = _attrs(doc)
    ev = doc.get("enrichedValues")
    ev = ev if isinstance(ev, dict) else {}
    reserved = bool(ev.get("reserved")) or bool(_int(a.get("gereserveerd")))
    sold = bool(_int(a.get("verkocht")))
    expected = bool(_int(a.get("verwacht")))
    status = "sold" if sold else "reserved" if reserved else "expected" if expected else "available"
    out: dict[str, Any] = {"status": status, "reserved": reserved}
    if doc.get("label"):
        out["label"] = str(doc["label"])
    return out


_COMBUSTION = re.compile(
    r"\b(cdi|tdi|hdi|bluehdi|dci|crdi|tsi|tfsi|d-4d|ecoboost|diesel|benzine|petrol)\b", re.I
)


def fuel_warning(doc: dict[str, Any]) -> str | None:
    """A note when the fuel says electric but the version names a combustion engine."""
    if str(doc.get("fuel")).lower() != "elektrisch":
        return None
    m = _COMBUSTION.search(str(doc.get("type") or "").split("|")[0])
    if not m:
        return None
    return f"listed as electric, but the version says {m.group(0)!r}: probably a combustion engine"


def summary(doc: dict[str, Any]) -> dict[str, Any]:
    a = _attrs(doc)
    tags = title_tags(doc)
    version = str(doc.get("type") or "").split("|")[0].strip() or None
    out: dict[str, Any] = {
        "id": str(doc.get("code") or ""),
        "title": " ".join(x for x in (doc.get("brand"), doc.get("model"), version) if x),
        "brand": doc.get("brand"),
        "model": doc.get("model"),
        "version": version,
        "condition": STATES.get(str(doc.get("state")), str(doc.get("state") or "").lower() or None),
        "fuel": doc.get("fuel"),
        "price_eur": _positive(doc.get("price")),
        "year": _positive(a.get("bouwjaar")),
        "first_registration": _date(a.get("datum_deel_1")),
        "km": _int(a.get("tellerstand")),
        "vehicle_type": VEHICLE_TYPES.get(str(a.get("voertuigsoort")), str(a.get("voertuigsoort") or "").lower() or None),
        "body": doc.get("bodywork"),
        "transmission": a.get("transmissie"),
        "color": a.get("basiskleur"),
        "vat": a.get("btw_marge"),
        "highlights": tags,
        "battery": battery(doc),
        "heat_pump": heat_pump(doc)["status"],
        "tow_hitch": tow_hitch(doc)["status"],
        "camera_360": camera_360(doc)["status"],
        "availability": reservation(doc),
        "location": location(doc),
        "url": doc_url(doc),
        "image": doc.get("image_url"),
    }
    warning = fuel_warning(doc)
    if warning:
        out["fuel_warning"] = warning
    return out


def doc_url(doc: dict[str, Any]) -> str | None:
    u = str(doc.get("url") or doc.get("slug") or "")
    return u if is_site_url(u) else None


def is_site_url(u: str) -> bool:
    return bool(re.match(r"https://www\.hedinautomotive\.be/[^\s?#]*$", u))


# ------------------------------------------------------------- detail page

def parse_detail(page: str) -> dict[str, Any]:
    """Facts from a car's page that are not in the stock record."""
    out: dict[str, Any] = {}
    m = re.search(
        r'id="vehicle-location".*?>\s*Locatie\s*</span>\s*<p[^>]*>(.*?)</p>\s*<p[^>]*>(.*?)</p>', page, re.S
    )
    if m:
        out["dealer"] = _text(m.group(1)) or None
        out["address"] = _text(m.group(2)) or None
        pc = re.search(r"\b(\d{4})\s+\S", out["address"] or "")
        out["postcode"] = pc.group(1) if pc else None
    phones = list(dict.fromkeys(re.findall(r'href="tel:([+\d][\d ()+/.-]{5,30})"', page)))
    if phones:
        out["phone"] = phones[0].strip()
    specs: dict[str, str] = {}
    for k, v in re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", page, re.S):
        k, v = _text(k), _text(v)
        if k and v and k not in specs:
            specs[k] = v
    if specs:
        out["specs"] = specs
    car = _ld_car(page)
    if car:
        vin = car.get("vehicleIdentificationNumber")
        if isinstance(vin, str) and re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin):
            out["vin"] = vin
        offers = car.get("offers")
        offers = offers if isinstance(offers, dict) else {}
        avail = str(offers.get("availability") or "")
        if avail:
            out["schema_availability"] = avail.rsplit("/", 1)[-1]
    packages = service_packages(page)
    if packages:
        out["service_packages"] = packages
    return out


def _ld_car(page: str) -> dict[str, Any] | None:
    for raw in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Car":
            return data
    return None


def service_packages(page: str) -> list[dict[str, Any]]:
    """The 'servicepakketten' table: per package its price, warranty term and other perks."""
    heads = list(re.finditer(r'<p class="font-weight-bold mb-0 text-truncate">\s*<span>(.*?)</span>\s*</p>\s*<p>(.*?)</p>', page, re.S))
    if not heads:
        return []
    labels: dict[str, str] = {}
    for key, val in re.findall(r'data-attribute="(\d+-\d+)"[^>]*>(.*?)</td>', page[: heads[0].start()], re.S):
        labels.setdefault(key, _text(val))
    out = []
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(page)
        cells = re.findall(r'data-attribute="(\d+-\d+)"[^>]*>(.*?)</td>', page[h.end() : end], re.S)
        perks: dict[str, str] = {}
        for key, val in cells:
            v = _text(val)
            if v and v != "-" and labels.get(key):
                perks.setdefault(labels[key], v)
        out.append({
            "name": _text(h.group(1)),
            "price_eur": _int(_text(h.group(2))),
            "warranty": perks.get("Garantietermijn"),
            "perks": perks,
        })
    return out


def detail(doc: dict[str, Any], page: dict[str, Any] | None) -> dict[str, Any]:
    out = summary(doc)
    out["heat_pump"] = heat_pump(doc)
    out["tow_hitch"] = tow_hitch(doc)
    out["camera_360"] = camera_360(doc)
    out["options"] = list(dict.fromkeys(_strings(doc.get("options"))))
    out["features"] = _strings(_attrs(doc).get("normalized_accessories"))
    page = page or {}
    loc = out["location"]
    for k in ("address", "phone"):
        if page.get(k):
            loc[k] = page[k]
    if page.get("dealer"):
        loc["dealer"] = page["dealer"]
    if page.get("postcode"):
        hit = geo.lookup(page["postcode"])
        if hit:
            loc["postcode"], loc["lat"], loc["lon"] = page["postcode"], hit[1], hit[2]
    loc["contact_url"] = out["url"]
    if page.get("vin"):
        out["vin"] = page["vin"]
    specs = page.get("specs") or {}
    out["specs"] = specs
    out["internal_number"] = specs.get("Intern nummer")
    packages = page.get("service_packages") or []
    included = next((p for p in packages if p["price_eur"] == 0), None)
    out["warranty"] = {
        "included": included["warranty"] if included else None,
        "included_package": included["name"] if included else None,
        "packages": packages,
        "note": (
            "warranty comes from the Hedin service packages on the car's page; "
            "new cars carry the manufacturer's warranty"
            if packages
            else "no service packages on the car's page: new cars carry the manufacturer's warranty, otherwise ask the dealer"
        ),
    }
    out["page_read"] = bool(page)
    created = _int(doc.get("created"))
    if created:
        out["listed_since"] = datetime.fromtimestamp(created).date().isoformat()
    return out
