"""A scripted stand-in for the model, so the three-agent graph, the tool calls and the guard run with no key and no network."""
from google.adk.models import BaseLlm, LlmResponse
from google.genai import types


def text(t):
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=t)]))


def call(_fn, **args):
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name=_fn, args=args))]))


def tool_responses(req):
    return sum(1 for c in req.contents for p in c.parts if p.function_response)


class Scripted(BaseLlm):
    """Plays one agent's part. `script` is a callable(llm_request) -> LlmResponse."""
    model: str = "scripted"
    script: object = None

    async def generate_content_async(self, llm_request, stream=False):
        yield self.script(llm_request)


def make_models(name_to_ask, checker_text):
    seen = []

    def q(req):
        seen.append("question_taker")
        return text(f"NAME={name_to_ask}; EIN=none; STATE=none")

    def r(req):
        seen.append("record_reader")
        n = tool_responses(req)
        return call("vet_nonprofit", name=name_to_ask) if n == 0 else call("staff_layoff_notices", name=name_to_ask) if n == 1 else text("records read")

    def c(req):
        seen.append("evidence_checker")
        return text(checker_text)

    return {"question_taker": Scripted(script=q), "record_reader": Scripted(script=r), "evidence_checker": Scripted(script=c)}, seen
