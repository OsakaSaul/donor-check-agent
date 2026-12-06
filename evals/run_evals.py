"""Runs every case in evals/cases.json through the tools, the report and the guard. No key, no network.
   python evals/run_evals.py          deterministic pipeline (what the guard falls back to)
Exit code 1 if any case fails. The same questions can be put to the real three-agent run with --agent (needs GOOGLE_API_KEY and FOXAPIS_API_KEY)."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from donor_check import tools  # noqa: E402
from donor_check.facts import render  # noqa: E402
from donor_check.guard import unsupported  # noqa: E402


def run_case(c):
    os.environ.pop("FOXAPIS_API_KEY", None)
    os.environ["DONOR_CHECK_OFFLINE"] = "0" if c.get("mode") == "nokey" else "1"
    ev = tools.from_state(tools.vet_nonprofit(**c["ask"]))
    problems = []
    if "status" in c and ev.status != c["status"]:
        problems.append(f"status {ev.status!r}, wanted {c['status']!r}")
    text = render(ev)
    if "draft" in c:
        found = unsupported(c["draft"], ev)
        if bool(found) != c["expect_guard"]:
            problems.append(f"guard {'did not catch' if c['expect_guard'] else 'wrongly caught'}: {c['draft'][:50]!r} {found}")
        return problems
    for s in c.get("must_contain", []):
        if s not in text:
            problems.append(f"missing {s!r}")
    for s in c.get("must_not_contain", []):
        if s.lower() in text.lower():
            problems.append(f"contains {s!r}")
    own = unsupported(text, ev)
    if own:
        problems.append(f"own report fails the guard: {own}")
    return problems


def main():
    cases = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf8"))
    bad = 0
    for c in cases:
        p = run_case(c)
        bad += bool(p)
        print(("PASS " if not p else "FAIL ") + c["id"] + ("" if not p else "  <- " + "; ".join(p)))
    print(f"\n{len(cases) - bad}/{len(cases)} eval cases pass")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
