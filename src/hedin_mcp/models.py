"""Facts per model that the dealer listing often leaves out, each with its source.

Researched 2026-12-28. A rule matches on brand, a regular expression over the
normalised "model version" text and an optional range of construction years.
The first matching rule wins, so specific rules come before general ones.
Text in the listing itself always has priority over these rules.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .util import norm

MB_EQA_BE = "https://www.vanmossel-mercedes-benz.be/vereenooghe/download/2022/pricelist-eqa-benl.pdf"
MB_EQA_PLUS = "https://ev-database.org/car/1698/Mercedes-Benz-EQA-250plus"
MB_EQB_BE = "https://www.vanmossel-mercedes-benz.be/vereenooghe/download/2022/pricelist-eqb_be_nl.pdf"
MB_EQB_FL = "https://mercedes-benz-media.co.uk/releases/1545"
MB_EQC_BE = "https://s3.eu-central-1.amazonaws.com/hedinautomotive-nl/a0fb19da-fba4-4b74-92d8-7edf257158b5/1660117869/pricelist.pdf"
MB_CLA = "https://media.mercedes-benz.com/en/press-kit/512dd185-9ea7-49cb-89b5-c24a2be1b257/article/667e9d5b-f25a-47aa-b9a7-5c1459633360"
MB_GLC = "https://media.mercedes-benz.com/en/press-kit/8fa9180e-edb4-4629-8c85-e2bc3c6e1468/article/c25c6609-7ee7-49f0-944f-f39a1f3b1141"
MB_GLB = "https://mercedes-benz-media.co.uk/assets/applications/original/50234-glb-electric.pdf"
MB_EQE_SUV_BE = "https://www.mercedes-benz.be/content/dam/belgium/passengercars/pricelist/pricelist-2023/june/BEL_NL_X294_EQE%20SUV_Prijslijst_MY804.pdf"
MB_EQS_SUV_BE = "https://www.mercedes-benz.be/content/dam/belgium/passengercars/pricelist/pricelist-2023/november/Prijslijst_EQS_SUV.pdf"
MB_ESPRINTER_1 = "https://media.mercedes-benz.com/en/article/e4f57e22-a332-4adb-bfd7-9545e323f80d"
SMART_1_BE = "https://be.smart.com/nl/models/hashtag-one/specifications/"
SMART_3_BE = "https://be.smart.com/nl/models/hashtag-three/specifications/"
SMART_5_UK = "https://uk.smart.com/en/models/hashtag-five/specifications/"
FIREFLY_BE = "https://s3.eu-central-1.amazonaws.com/hedinautomotive-nl/6f2f2008-b3b0-485d-928f-b894adb7f57a/1765442925/pricelist.pdf"
TOYOTA_BZ4X_EU = "https://newsroom.toyota.eu/the-all-new-toyota-bz4x/"
TOYOTA_BZ4X_TOURING_BE = "https://cdn.assets.prezly.com/c99ee6e3-23e9-45a5-932b-1485c7e603d7/-/inline/no/bZ4X%20Touring%20Pricelist%20BE.pdf"
BYD_SEAL_BE = "https://press.bydauto.be/byd-onthult-de-prijs-van-de-byd-seal-de-dynamische-100-elektrische-sedan"
LOTUS_ELETRE = "http://res.cloudinary.com/ho5waxsnl/image/upload/q_auto/9gqr5kyy7hqy9sxkzq1yrqjbt9j4.pdf"
LOTUS_EMEYA = "https://res.cloudinary.com/ho5waxsnl/image/upload/q_auto/291q4r9kzvf9l1qz6y1l1cqltuuz.pdf"


@dataclass(frozen=True)
class Battery:
    brand: str
    pattern: str
    kwh: float
    kind: str  # "usable" (net) or "gross"
    source: str
    year_from: int = 0
    year_to: int = 0


# fmt: off
BATTERIES = [
    Battery("mercedes-benz", r"^eqa 250\+", 70.5, "usable", MB_EQA_PLUS),
    Battery("mercedes-benz", r"^eqa (250|300|350)\b", 66.5, "usable", MB_EQA_BE),
    Battery("mercedes-benz", r"^eqb 250\+", 70.5, "usable", MB_EQB_FL),
    Battery("mercedes-benz", r"^eqb (250|300|350)\b", 66.5, "usable", MB_EQB_BE),
    Battery("mercedes-benz", r"^eqc 400\b", 80, "usable", MB_EQC_BE),
    Battery("mercedes-benz", r"^cla 250\+", 85, "usable", MB_CLA, 2025),
    Battery("mercedes-benz", r"^cla 200\b", 58, "usable", MB_CLA, 2025),
    Battery("mercedes-benz", r"^glc 400 4matic", 94, "usable", MB_GLC, 2025),
    Battery("mercedes-benz", r"^glb 250\+", 85, "usable", MB_GLB, 2026),
    Battery("mercedes-benz", r"^eqe (suv )?(300|350\+?|500|43)\b.*\bsuv\b|^eqe suv\b", 90.6, "usable", MB_EQE_SUV_BE, 2022, 2025),
    Battery("mercedes-benz", r"^eqs (suv )?450\+.*\bsuv\b|^eqs suv 450\+", 118, "usable", MB_EQS_SUV_BE, 2024),
    Battery("mercedes-benz", r"^(e)?sprinter esprinter\b.*\b47 ?kwh|^esprinter\b.*\b47 ?kwh", 47, "usable", MB_ESPRINTER_1, 0, 2023),
    Battery("smart", r"^#[13] .*\b(pure|pro)\b(?!\+)", 47, "usable", SMART_1_BE),
    Battery("smart", r"^#[13]\b", 62, "usable", SMART_1_BE),
    Battery("smart", r"^#5\b", 94, "usable", SMART_5_UK),
    Battery("firefly", r"^firefly\b", 41.2, "usable", FIREFLY_BE),
    Battery("toyota", r"^bz4x touring\b|^bz4x .*\btouring\b", 71, "usable", TOYOTA_BZ4X_TOURING_BE, 2025),
    Battery("toyota", r"^bz4x\b", 71.4, "gross", TOYOTA_BZ4X_EU, 2022, 2025),
    Battery("byd", r"^seal\b", 82.5, "usable", BYD_SEAL_BE),
    Battery("lotus", r"^eletre\b", 109, "usable", LOTUS_ELETRE),
    Battery("lotus", r"^emeya\b", 98.9, "usable", LOTUS_EMEYA),
]
# fmt: on

def model_text(doc: dict[str, Any]) -> str:
    """ "model version", normalised. smart sells a "#3 Pro" model with the trim ("PRO+") in the
    version, so the "pro" in that model name is dropped."""
    model = re.sub(r"^(#\d) pro$", r"\1", norm(doc.get("model")))
    version = str(doc.get("type") or "").split("|")[0]
    return norm(f"{model} {version}")


def _year(doc: dict[str, Any]) -> int:
    attrs = doc.get("attributes")
    y = attrs.get("bouwjaar") if isinstance(attrs, dict) else None
    return y if isinstance(y, int) and not isinstance(y, bool) else 0


def _in_years(year: int, lo: int, hi: int) -> bool:
    if not lo and not hi:
        return True
    return bool(year) and (not lo or year >= lo) and (not hi or year <= hi)


def battery_rule(doc: dict[str, Any]) -> Battery | None:
    brand = norm(doc.get("brand"))
    text = model_text(doc)
    year = _year(doc)
    for r in BATTERIES:
        if norm(r.brand) != brand or not re.search(r.pattern, text) or not _in_years(year, r.year_from, r.year_to):
            continue
        return r
    return None
