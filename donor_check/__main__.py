"""CLI demo.   python -m donor_check "American Breast Cancer Association" --offline
   --offline : saved real captures, no key, no network (3 charities)
   --agent   : run the three ADK agents with a Gemini model (needs GOOGLE_API_KEY and FOXAPIS_API_KEY set by you)
Without --agent the answer is the plain report built by code from the records, which is also what the guard falls back to."""
import argparse
import asyncio
import os
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="donor_check")
    ap.add_argument("name", nargs="?", default="", help="the charity name; or leave out and use --ein")
    ap.add_argument("--ein", default="")
    ap.add_argument("--state", default="")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--agent", action="store_true")
    a = ap.parse_args(argv)
    if a.offline:
        os.environ["DONOR_CHECK_OFFLINE"] = "1"
    from . import tools
    from .facts import render
    if not a.agent:
        print(render(tools.from_state(tools.vet_nonprofit(name=a.name, ein=a.ein, state=a.state))))
        return 0
    from google.adk.runners import InMemoryRunner
    from google.genai import types
    from .agent import root_agent

    async def run():
        runner = InMemoryRunner(agent=root_agent, app_name="donor_check")
        session = await runner.session_service.create_session(app_name="donor_check", user_id="u")
        msg = types.Content(role="user", parts=[types.Part(text=f"Check {a.name}" + (f", state {a.state}" if a.state else "") + (f", EIN {a.ein}" if a.ein else ""))])
        async for ev in runner.run_async(user_id="u", session_id=session.id, new_message=msg):
            if ev.author == "evidence_checker" and ev.content and ev.content.parts and ev.is_final_response():
                print("".join(p.text or "" for p in ev.content.parts))
    asyncio.run(run())
    return 0


if __name__ == "__main__":
    sys.exit(main())
