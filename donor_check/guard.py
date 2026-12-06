"""The evidence checker, as code. A written answer passes only if every claim in it is backed by a fact we hold."""
from __future__ import annotations

import re

from .facts import HELP_LINKS, VERDICT_WORDS, Evidence

URL = re.compile(r"https?://[^\s)\]>\"']+")
NUMBER = re.compile(r"\$\s?[\d,.]+(?:\s?(?:million|billion|thousand))?|\b\d[\d,.]*\s?(?:percent|%)", re.I)
ALL_CLEAR = re.compile(r"\b(all clear|nothing wrong|no problems?|no issues?|clean record|clean bill|nothing to worry|nothing suspicious|checks out|is fine)\b", re.I)
NONE_CLAIM = re.compile(r"\b(nothing (was )?found|no records? (exist|found)|does not exist|doesn't exist|not registered)\b", re.I)


def _norm_num(s: str) -> str:
    return re.sub(r"[\s,]", "", s.lower().replace("percent", "%"))


def unsupported(answer: str, ev: Evidence) -> list[str]:
    """Problems found in an answer. Empty list means every link and figure traces to a fact and no verdict is given."""
    problems: list[str] = []
    text = answer or ""
    if not text.strip():
        return ["empty answer"]
    if m := VERDICT_WORDS.search(text):
        problems.append(f"verdict wording: {m.group(0)!r}")
    if m := ALL_CLEAR.search(text):
        problems.append(f"all-clear wording: {m.group(0)!r}")
    allowed = {u.rstrip(".,;") for u in ev.urls()} | set(HELP_LINKS)
    for u in URL.findall(text):
        if u.rstrip(".,;") not in allowed:
            problems.append(f"link not in the records: {u}")
    held = " ".join(f.text for f in ev.facts)
    held_nums = {_norm_num(n) for n in NUMBER.findall(held)}
    for n in NUMBER.findall(text):
        if _norm_num(n) not in held_nums:
            problems.append(f"figure not in the records: {n}")
    if ev.status == "not_checked" and NONE_CLAIM.search(text.replace("not the same as nothing found", "")):
        problems.append("says nothing was found when the search did not run")
    if ev.status == "found" and not ev.facts:
        problems.append("claims records but holds no facts")
    return problems
