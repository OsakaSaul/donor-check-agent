# Give Check

Before you give to a charity, check what public records say about it. Every fact comes with a link to the record. There is no score and no verdict.

Built with Google's Agent Development Kit (ADK 2.x, Python) as three cooperating agents:

| Agent | Job |
|---|---|
| `question_taker` | works out which organization is meant (name, EIN, state); asks when unclear |
| `record_reader` | calls the record tools. Every fact it gets carries its link |
| `evidence_checker` | writes the answer from those facts only. A code guard (`donor_check/guard.py`) then rejects any answer that adds a link, a figure, a verdict or an all-clear the records do not hold, and swaps in the plain report built by code |

The honesty rules are code, not a prompt (`donor_check/facts.py`, `guard.py`):

- A name is not an identifier. If several organizations match, nothing is read out about any of them; the agent asks which one.
- Nothing found is not a warning sign and not a clearance, and it says both.
- A source that did not run is "not checked", never "nothing found".
- A fact without a record link is dropped. The service's own verdict label is not passed on.
- What was not checked (state charity registration, news, court records) is always listed.

Records: the IRS exempt organizations file, the IRS automatic-revocation list and the latest filed return, through the FoxAPIs nonprofit check (snapshot mode), plus a free search of state layoff notices filed under the exact name. United States only.

## Run it

```
python -m venv .venv && .venv\Scripts\pip install -r requirements.txt     (use .venv/bin on macOS or Linux)
python -m donor_check "American Breast Cancer Association" --offline      # saved real captures, no key, no network
python -m donor_check "Pencils of Promise" --offline
python -m donor_check --ein 53-0196605 --offline
python -m unittest discover -s tests -t .                                  # 26 tests
python evals/run_evals.py                                                  # 11 eval cases
```

`--offline` uses three saved real answers (captured 2026-11-25; Pencils of Promise, American Breast Cancer Association, American National Red Cross), exact name or EIN only. One query, "red cross", returns a made-up two-candidate list so the "which one do you mean" path can be tested; the real service describes its candidate list in its own documentation.

With a real model and real records (you set both yourself; the code never reads a key from a file):

```
set GOOGLE_API_KEY=...        a Gemini API key (Google AI Studio has a free tier)
set FOXAPIS_API_KEY=...       a free key with no card: https://foxapis.com/trial/
python -m donor_check "Pencils of Promise" --state NY --agent
adk web                        the ADK developer UI (root_agent is in donor_check/agent.py)
```

The model name defaults to `gemini-flash-latest`; change it with `DONOR_CHECK_MODEL`.

## What the tests prove, and what they do not

The 26 tests and 11 eval cases run with no key and no network. The agent tests run the real three-agent ADK graph with a scripted stand-in for the model (`tests/stub_model.py`), so they prove the wiring, the tool calls, the state passing and that the guard replaces a bad answer. They do not prove how a real Gemini model words its answers; that needs a live run with the keys above. The guard makes the worst case safe: whatever the model writes, a verdict, an invented link or an invented figure is replaced by the plain report.

MIT licence. This lists public records. It is not legal or financial advice and does not say whether to give.
