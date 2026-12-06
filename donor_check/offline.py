"""Saved captures of real nonprofit_vet answers (2026-11-25), so the agent runs with no key and no network."""
from __future__ import annotations

import json
import re
from pathlib import Path

_DIR = Path(__file__).parent / "fixtures"


def _load():
    out = []
    for p in sorted(_DIR.glob("nonprofit_vet-*.json")):
        d = json.loads(p.read_text(encoding="utf8"))
        out.append((d["subject"], d["request"]["body"].get("ein", ""), d["response"]))
    return out


def _n(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def lookup(name: str = "", ein: str = ""):
    """Exact EIN or exact (case and punctuation insensitive) name only. Anything else is 'resolved: false' with no candidates."""
    for subject, e, resp in _load():
        if ein and re.sub(r"\D", "", ein) == re.sub(r"\D", "", e):
            return resp
        legal = (resp.get("organization") or {}).get("name", "")
        if name and _n(name) in (_n(subject), _n(legal)):
            return resp
    if _n(name) in ("red cross", "american red"):  # a deliberately ambiguous query for the evals
        return {"resolved": False, "candidates": [{"name": "AMERICAN NATIONAL RED CROSS", "state": "DC"}, {"name": "AMERICAN RED CROSS OF GREATER NEW YORK", "state": "NY"}]}
    return {"resolved": False}
