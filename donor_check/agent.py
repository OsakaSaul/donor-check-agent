"""Give Check as a multi-agent design on Google's Agent Development Kit (ADK).

question_taker  -> works out which organization is meant, asks when it is unclear
record_reader   -> calls the record tools; every fact it gets carries a link
evidence_checker-> writes the answer from those facts only; a code guard then rejects any answer that
                   adds a link, a figure, a verdict or an all-clear that the records do not hold
"""
from __future__ import annotations

import os

from google.adk import Workflow
from google.adk.agents import LlmAgent
from google.adk.models import LlmResponse
from google.genai import types

from . import tools
from .facts import render
from .guard import unsupported

MODEL = os.environ.get("DONOR_CHECK_MODEL", "gemini-flash-latest")

RULES = (
    "Rules you never break: say only what the records give you; give every fact with its link; "
    "a name is not an identifier, so when more than one organization matches, ask which one and read out nothing about any; "
    "nothing found is not a warning sign and not a clearance; a source that did not run is 'not checked', never 'nothing found'; "
    "give no verdict, no score, no advice to give or not to give."
)

QUESTION = (
    "You take the person's question about a charity. Pull out the organization's exact name, and the EIN or two-letter state if they gave one. "
    "If no organization is named, ask for it in one short sentence. Reply with just: NAME=<name>; EIN=<ein or none>; STATE=<state or none>. "
    + RULES
)
READER = (
    "Question details: {ask}\n"
    "Call vet_nonprofit with the name, EIN and state. Then call staff_layoff_notices with the exact name. "
    "Reply with the facts exactly as the tools returned them (their ids and links), the status, and what was not checked. Add nothing. " + RULES
)
CHECKER = (
    "Records found: {records}\n"
    "Write the answer for the person in plain words, short, from those records only. Quote each fact with its [id] and its link. "
    "If the status is ambiguous, ask which organization. If none_under_name, say nothing is filed under that exact name and that this is not a warning sign. "
    "If not_checked, say it was not checked. List what was not checked. End by saying you give no verdict and a name match is not proof of identity. " + RULES
)


def _guard(callback_context, llm_response: LlmResponse):
    """Replaces the written answer with the plain report when it holds anything the records do not."""
    state = callback_context.state
    if "evidence" not in state:
        return None
    ev = tools.from_state(state["evidence"])
    text = "".join(p.text or "" for p in (llm_response.content.parts if llm_response.content else []))
    problems = unsupported(text, ev)
    state["guard_problems"] = problems
    if not problems:
        return None
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=render(ev))]))


def build_agent(model: str = MODEL, models: dict | None = None) -> Workflow:
    """models: optional {agent name: model object}, used by tests to stand in for the model (see tests/stub_model.py)."""
    pick = lambda name: (models or {}).get(name, model)  # noqa: E731
    question = LlmAgent(name="question_taker", model=pick("question_taker"), instruction=QUESTION, output_key="ask")
    reader = LlmAgent(name="record_reader", model=pick("record_reader"), instruction=READER, tools=[tools.vet_nonprofit, tools.staff_layoff_notices], output_key="records")
    checker = LlmAgent(name="evidence_checker", model=pick("evidence_checker"), instruction=CHECKER, after_model_callback=_guard)
    return Workflow(name="donor_check", description="Checks a charity against public records before you give: every fact linked, no verdict.", edges=[("START", question), (question, reader), (reader, checker)])


root_agent = build_agent()  # `adk run donor_check` and `adk web` look for this name
