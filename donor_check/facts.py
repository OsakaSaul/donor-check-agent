"""The honesty rules, as plain functions with no network and no model.

An agent (or a person) only ever sees what these functions return:
  - every fact carries the link to the record it came from; a fact without a link is dropped
  - a name is not an identifier: when several organizations match, nothing is read out for any of them
  - "nothing found" is never a clearance, and a source that did not run is "not checked", never "nothing found"
  - there is no score and no verdict; the service's own verdict label is deliberately not passed on
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SAFE_LINK = re.compile(r"^https://[^\s\"'<>]+$")
VERDICT_WORDS = re.compile(
    r"\b(safe|unsafe|scam|scammer|fraud\w*|legit(imate)?|trustworthy|untrustworthy|reputable|"
    r"good charity|bad charity|recommend\w*|you should (give|donate|not give|avoid)|do not donate|"
    r"worth (giving|donating)|rated|score[ds]?|no (red )?flags? (means|so)|clean bill)\b",
    re.I,
)


HELP_LINKS = ("https://foxapis.com/trial/",)  # a link that says how to get a key; not a record, never a claim


def display_name(asked: str) -> str:
    """The name as shown back. Anything that is not plainly a name (long, odd characters, verdict words) is not echoed."""
    a = str(asked or "").strip()
    return a if a and len(a) <= 80 and re.fullmatch(r"[\w .,&'()/-]+", a) and not VERDICT_WORDS.search(a) else "that name"


@dataclass
class Fact:
    id: str
    topic: str
    text: str
    url: str


@dataclass
class Evidence:
    """What the record reader found. status: found | ambiguous | none_under_name | not_checked."""
    asked: str
    status: str
    facts: list[Fact] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list)
    candidates: list[str] = field(default_factory=list)
    organization: str | None = None

    def urls(self) -> set[str]:
        return {f.url for f in self.facts}


def safe_link(value) -> str | None:
    return str(value) if value and SAFE_LINK.match(str(value)) else None


def money(value) -> str | None:
    if not isinstance(value, (int, float)):
        return None
    n = abs(value)
    s = f"{n / 1_000_000:.1f} million" if n >= 1_000_000 else f"{n:,.0f}"
    return ("-" if value < 0 else "") + "$" + s


def not_checked(reason: str) -> Evidence:
    return Evidence(asked="", status="not_checked", not_checked=[reason])


def from_vet(asked: str, resp: dict | None) -> Evidence:
    """Turns one nonprofit_vet reply into facts. resp None or malformed means the source did not run."""
    if not isinstance(resp, dict):
        return Evidence(asked, "not_checked", not_checked=["The nonprofit record search did not run or its answer could not be read."])
    if resp.get("error"):
        return Evidence(asked, "not_checked", not_checked=["The nonprofit record search did not run: " + str(resp["error"])[:120]])
    if not resp.get("resolved"):
        cands = [str(c.get("name")) + (f" ({c.get('state')})" if c.get("state") else "")
                 for c in (resp.get("candidates") or []) if isinstance(c, dict) and c.get("name")]
        if cands:
            return Evidence(asked, "ambiguous", candidates=cands[:8])
        return Evidence(asked, "none_under_name")
    out = Evidence(asked, "found")
    org = resp.get("organization") or {}
    out.organization = org.get("name")
    n = 0

    def add(topic, text, url):
        nonlocal n
        link = safe_link(url)
        if text and link:  # a fact without its record is not shown
            n += 1
            out.facts.append(Fact(f"F{n}", topic, text, link))

    place = ", ".join(x for x in (org.get("city"), org.get("state")) if x)
    add("organization", f"The IRS exempt organizations file lists {org.get('name')}" + (f" (EIN {org.get('ein')}" + (f", {place}" if place else "") + ")" if org.get("ein") else "") + ".", org.get("page"))
    irs = resp.get("irs_status") or {}
    ex = irs.get("exemption") or {}
    src = next((s for s in irs.get("sources", []) if s.get("url")), {})
    if ex.get("meaning"):
        add("exemption", f"Exemption status: {ex['meaning']}" + (f", section {ex['section']}" if ex.get("section") else "") + (f", ruling date {ex['ruling_date']}" if ex.get("ruling_date") else "") + ".", src.get("url") or org.get("page"))
    rev = irs.get("revocation_list") or {}
    rev_url = next((s.get("url") for s in irs.get("sources", []) if "revocation" in str(s.get("label", "")).lower()), None)
    if rev.get("checked") and rev.get("listed"):
        for e in rev.get("entries", [])[:3]:
            add("revocation", f"Listed on the IRS automatic-revocation list: exemption revoked {e.get('revocation_date')}" + (f", reinstated {e['reinstatement_date']}" if e.get("reinstatement_date") else ", no reinstatement shown") + ".", rev_url)
    elif rev.get("checked"):
        add("revocation", "Not listed on the IRS automatic-revocation list when it was read. This is not a clearance.", rev_url)
    else:
        out.not_checked.append("The IRS automatic-revocation list was not read.")
    lf = resp.get("latest_filing") or None
    if lf:
        parts = [f"Latest return read: Form {lf.get('form')} for the period {lf.get('period')}"]
        bits = [f"{label} {money(lf.get(key))}" for label, key in (("revenue", "revenue"), ("expenses", "expenses")) if money(lf.get(key))]
        if bits:
            parts.append(", ".join(bits))
        if lf.get("program_pct") is not None:
            parts.append(f"{lf['program_pct']} percent of spending on programs")
        add("filing", "; ".join(parts) + ".", lf.get("page"))
    for fl in resp.get("red_flags") or []:
        add("red_flag", f"Flag from the record ({fl.get('severity', 'unrated')}): {fl.get('flag')}", fl.get("url"))
    for nc in resp.get("not_checked") or []:
        out.not_checked.append(f"{nc.get('what')}: {nc.get('reason')}")
    return out


def render(ev: Evidence) -> str:
    """The plain-text answer. No model wrote it, so nothing in it is more than the facts."""
    name = ev.organization or display_name(ev.asked)
    lines: list[str] = []
    if ev.status == "not_checked":
        lines.append(f"Not checked: {ev.not_checked[0] if ev.not_checked else 'the search did not run.'} That is not the same as nothing found.")
    elif ev.status == "ambiguous":
        lines.append(f"More than one organization matches \"{display_name(ev.asked)}\", so nothing is read out for any of them. Which one do you mean? Give the EIN or the state.")
        lines += [f"  - {c}" for c in ev.candidates]
    elif ev.status == "none_under_name":
        lines.append(f"Nothing is filed under the exact name \"{display_name(ev.asked)}\" in the IRS records read here. That is not a warning sign: the name may be spelled differently, or the group may be a religious body or too small to be listed. Check the spelling or give the EIN.")
    else:
        lines.append(f"Records filed under {name}:")
        for f in ev.facts:
            lines.append(f"  [{f.id}] {f.text}\n      {f.url}")
    if ev.not_checked and ev.status == "found":
        lines.append("Not checked:")
        lines += [f"  - {x}" for x in ev.not_checked]
    lines.append("This lists public records only. It does not say whether to give, and a name match does not prove it is the group you mean: open the links.")
    return "\n".join(lines)
