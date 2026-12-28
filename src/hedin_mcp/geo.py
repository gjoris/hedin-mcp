"""Belgian postcode -> approximate coordinates (GeoNames, CC BY 4.0)."""

from __future__ import annotations

import math
from functools import lru_cache
from importlib import resources


@lru_cache(maxsize=1)
def postcodes() -> dict[str, tuple[str, float, float]]:
    out: dict[str, tuple[str, float, float]] = {}
    text = resources.files(__package__).joinpath("data/be_postcodes.tsv").read_text("utf-8")
    for line in text.splitlines()[1:]:
        pc, place, lat, lon = line.split("\t")
        out[pc] = (place, float(lat), float(lon))
    return out


def lookup(postcode: str | int) -> tuple[str, float, float] | None:
    pc = str(postcode).strip()
    hit = postcodes().get(pc)
    if hit:
        return hit
    # Some postcodes (e.g. company/PO codes) are missing; fall back to the
    # nearest lower code in the same hundred, which is usually the same area.
    if pc.isdigit() and len(pc) == 4:
        n = int(pc)
        for cand in range(n - 1, (n // 100) * 100 - 1, -1):
            hit = postcodes().get(str(cand))
            if hit:
                return hit
    return None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# Hedin's stock names a place ("plaatsnaam") per car, not an address. These
# are the postcodes of the Hedin sites in those places (several towns share a
# name, e.g. Kapellen 2950 and 3381). Other places fall back to the table.
PLACE_POSTCODES = {
    "aalst": "9320",
    "antwerpen": "2000",
    "antwerpen linkeroever": "2050",
    "berlaar": "2590",
    "boortmeerbeek": "3190",
    "brasschaat": "2930",
    "brecht": "2960",
    "brussel": "1000",
    "brussels": "1000",
    "dison": "4820",
    "geel": "2440",
    "gent": "9000",
    "kapellen": "2950",
    "kontich": "2550",
    "lier": "2500",
    "lokeren": "9160",
    "maldegem": "9990",
    "ninove": "9400",
    "sint-martens-latem": "9830",
    "sint-niklaas": "9100",
    "sint-pieters-leeuw": "1600",
    "turnhout": "2300",
    "wemmel": "1780",
    "wilrijk": "2610",
    "willebroek": "2830",
    "zottegem": "9620",
}


def _key(name: str) -> str:
    return " ".join(name.strip().lower().replace("(", " ").replace(")", " ").split())


def place(name: str | None) -> tuple[str, str, float, float] | None:
    """(postcode, place, lat, lon) for a Hedin place name, or None when unknown."""
    if not name:
        return None
    key = _key(name)
    pc = PLACE_POSTCODES.get(key)
    if pc is None:
        pc = next((p for p, (n, _, _) in sorted(postcodes().items()) if _key(n) == key), None)
    hit = lookup(pc) if pc else None
    return (pc, hit[0], hit[1], hit[2]) if pc and hit else None
