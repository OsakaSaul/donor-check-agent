"""Tools the record-reader agent can call. They return plain dicts; the keyed one never runs without a key the user set themselves."""
from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Optional

from . import offline
from .facts import Evidence, Fact, from_vet, safe_link, render

API = "https://api.foxapis.com/v1/nonprofit_vet"
FREE_MCP = "https://foxapis.com/mcp/free"
_SUFFIX = re.compile(r"\b(incorporated|inc|corporation|corp|company|co|llc|ltd|limited|foundation|fund|the)\b")


def norm(name: str) -> str:
    return re.sub(r"\s+", " ", _SUFFIX.sub(" ", re.sub(r"[^a-z0-9]+", " ", str(name).lower()))).strip()


def _post(url: str, body: dict, headers: dict, timeout: int = 25):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream", **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https endpoints)
        return r.read().decode()


def _to_state(evidence: Evidence) -> dict:
    return {"asked": evidence.asked, "status": evidence.status, "organization": evidence.organization,
            "facts": [f.__dict__ for f in evidence.facts], "not_checked": evidence.not_checked, "candidates": evidence.candidates}


def from_state(d: dict) -> Evidence:
    return Evidence(d["asked"], d["status"], [Fact(**f) for f in d.get("facts", [])], d.get("not_checked", []), d.get("candidates", []), d.get("organization"))


def vet_nonprofit(name: str = "", ein: str = "", state: str = "", tool_context=None) -> dict:
    """Look up a US charity in IRS public records: exemption status, the automatic-revocation list, the latest filed return.

    Give the exact legal name, or the EIN if you have it (an EIN is exact). Add the two-letter state if the name is common.
    Returns facts, each with its own link, plus a list of things that were not checked. If several organizations match,
    returns status "ambiguous" and nothing about any of them: ask the person which one.

    Args:
        name: the charity's name as the person gave it.
        ein: the EIN, with or without the dash; leave empty if unknown.
        state: two-letter US state, optional.
    """
    asked = (name or ein).strip()
    if not asked:
        ev = Evidence("", "not_checked", not_checked=["No name or EIN was given."])
    elif os.environ.get("DONOR_CHECK_OFFLINE") == "1":
        ev = from_vet(asked, offline.lookup(name, ein))
    else:
        key = os.environ.get("FOXAPIS_API_KEY", "")
        if not key:
            ev = Evidence(asked, "not_checked", not_checked=["No FoxAPIs key is set in this environment, so the IRS record search did not run. A free key with no card is at https://foxapis.com/trial/"])
        else:
            body = {"mode": "snapshot", **({"ein": ein} if ein else {"name": name}), **({"state": state} if state else {})}
            try:
                resp = json.loads(_post(API, body, {"Authorization": f"Bearer {key}"}))
            except Exception as exc:  # network, status, or unreadable body: the search did not run
                resp = {"error": type(exc).__name__}
            ev = from_vet(asked, resp)
    if tool_context is not None:
        tool_context.state["evidence"] = _to_state(ev)
    return _to_state(ev)


def staff_layoff_notices(name: str, tool_context=None) -> dict:
    """Free check: state layoff notices (WARN) filed under the exact employer name, with the link to each. A charity's own staff layoffs, not a verdict on it.

    Args:
        name: the charity's exact name.
    """
    if os.environ.get("DONOR_CHECK_OFFLINE") == "1":
        return {"status": "not_checked", "reason": "Offline mode: this free search is not run offline.", "notices": []}
    try:
        raw = _post(FREE_MCP, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search_layoff_notices", "arguments": {"company": name}}}, {})
        m = re.search(r"^data: (.*)$", raw, re.M)
        data = json.loads(m.group(1) if m else raw)["result"]
        sc = data.get("structuredContent") or json.loads(data["content"][0]["text"])
        if sc.get("limit_reached"):
            return {"status": "not_checked", "reason": "Today's free searches are used up.", "notices": []}
        rows = [r for r in sc.get("results", []) if norm(r.get("name", "")) == norm(name) and safe_link(r.get("link"))]
        out = [{"name": r["name"], "date": r.get("date"), "state": r.get("state"), "link": r["link"]} for r in rows[:5]]
        return {"status": "found" if out else "none_under_name", "notices": out}
    except Exception:
        return {"status": "not_checked", "reason": "The free search could not be reached.", "notices": []}
