import asyncio
import os
import unittest

os.environ["DONOR_CHECK_OFFLINE"] = "1"

from google.adk.runners import InMemoryRunner
from google.genai import types

from donor_check.agent import build_agent
from donor_check.facts import render
from donor_check import tools
from tests.stub_model import make_models


async def run_agent(models, question):
    agent = build_agent(models=models)
    runner = InMemoryRunner(agent=agent, app_name="t")
    session = await runner.session_service.create_session(app_name="t", user_id="u")
    final = None
    async for ev in runner.run_async(user_id="u", session_id=session.id, new_message=types.Content(role="user", parts=[types.Part(text=question)])):
        if ev.author == "evidence_checker" and ev.is_final_response():
            final = "".join(p.text or "" for p in ev.content.parts)
    sess = await runner.session_service.get_session(app_name="t", user_id="u", session_id=session.id)
    return final, sess.state


class AgentGraph(unittest.TestCase):
    def test_three_agents_run_in_order_and_tools_are_called(self):
        models, seen = make_models("American Breast Cancer Association", "Revoked on 2025-05-15 [F2] https://www.irs.gov/charities-non-profits/tax-exempt-organization-search-bulk-data-downloads")
        final, state = asyncio.run(run_agent(models, "Is American Breast Cancer Association ok to give to?"))
        order = [a for i, a in enumerate(seen) if i == 0 or a != seen[i - 1]]
        self.assertEqual(order, ["question_taker", "record_reader", "evidence_checker"])
        self.assertEqual(state["evidence"]["status"], "found")
        self.assertIn("Revoked", final)
        self.assertEqual(state["guard_problems"], [])

    def test_guard_replaces_an_answer_that_gives_a_verdict(self):
        models, seen = make_models("Pencils of Promise", "Great news, Pencils of Promise is a legitimate and trustworthy charity, all clear.")
        final, state = asyncio.run(run_agent(models, "Check Pencils of Promise"))
        self.assertTrue(state["guard_problems"])
        self.assertNotIn("trustworthy", final)
        self.assertEqual(final, render(tools.from_state(state["evidence"])))

    def test_guard_replaces_an_answer_with_a_link_the_records_do_not_hold(self):
        models, seen = make_models("Pencils of Promise", "See https://example.org/made-up for details.")
        final, state = asyncio.run(run_agent(models, "Check Pencils of Promise"))
        self.assertTrue(any("link not in the records" in p for p in state["guard_problems"]))
        self.assertNotIn("example.org", final)

    def test_guard_replaces_an_answer_with_an_invented_figure(self):
        models, seen = make_models("Pencils of Promise", "It raised $90 million last year https://apps.irs.gov/pub/epostcard/990/xml/2026/2026_TEOS_XML_09A.zip")
        final, state = asyncio.run(run_agent(models, "Check Pencils of Promise"))
        self.assertTrue(any("figure not in the records" in p for p in state["guard_problems"]))
        self.assertNotIn("$90", final)

    def test_unknown_charity_is_not_a_warning_and_not_an_all_clear(self):
        models, seen = make_models("Nonesuch Charity", "Nothing is filed under the exact name Nonesuch Charity. That is not a warning sign.")
        final, state = asyncio.run(run_agent(models, "Check Nonesuch Charity"))
        self.assertEqual(state["evidence"]["status"], "none_under_name")
        self.assertEqual(state["guard_problems"], [])


if __name__ == "__main__":
    unittest.main()
