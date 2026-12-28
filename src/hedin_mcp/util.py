"""Small text helpers shared by the parsers and the model rules."""

from __future__ import annotations

import re
from typing import Any


def norm(s: Any) -> str:
    """Lower case, accents and punctuation folded to spaces (keeps '#' and '+')."""
    t = str(s or "").lower()
    for a, b in (("é", "e"), ("è", "e"), ("ë", "e"), ("ê", "e"), ("ä", "a"), ("à", "a"), ("ö", "o"), ("ü", "u"), ("ï", "i")):
        t = t.replace(a, b)
    return " ".join(re.sub(r"[^a-z0-9#+]+", " ", t).split())
