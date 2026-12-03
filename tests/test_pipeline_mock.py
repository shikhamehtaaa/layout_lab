"""End-to-end pipeline test with a scripted fake LLM (no network, no cost).
Checks the ADK wiring: tools, state, guardrail retry loop and structured output."""
import asyncio
import json

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

import pipeline
import room_agent.agent as agent_mod
from core.guardrails import GuardrailVerdict
from core.models import DesignRequest, Opening, Room

BAD = [{"item_id": "SOFA-001", "x_in": 80, "y_in": 88, "rotation": 0}]   # sticks out of the room
GOOD = [{"item_id": "SOFA-001", "x_in": 40, "y_in": 88, "rotation": 0}]


class FakeLlm(BaseLlm):
    model: str = "fake"
    calls: int = 0

    async def generate_content_async(self, llm_request, stream=False):
        is_designer = bool(llm_request.tools_dict)
        last = llm_request.contents[-1].parts[0] if llm_request.contents else None
        if is_designer:
            if last is not None and last.text:  # a fresh user message
                yield _call("get_room_brief", {})
            elif last is not None and last.function_response and last.function_response.name == "get_room_brief":
                # First round: submit a bad layout so the output guardrail must reject it.
                FakeLlm.calls += 1
                yield _call("check_layout", {"placements": BAD if FakeLlm.calls == 1 else GOOD})
            else:
                coords = BAD if FakeLlm.calls == 1 else GOOD
                p = coords[0]
                yield _text(f"PLACE SOFA-001 | {p['x_in']} | {p['y_in']} | 0 | cozy\nSUMMARY ok\nNOTES none")
        else:
            draft = llm_request.config.system_instruction or ""
            x = 80 if "| 80 |" in str(draft) else 40
            yield _text(json.dumps({
                "summary": "A loveseat on the north wall.", "notes": "",
                "placements": [{"item_id": "SOFA-001", "x_in": x, "y_in": 88, "rotation": 0, "reason": "cozy"}],
                "accessories": [],
            }))


def _call(name, args):
    return LlmResponse(content=types.Content(role="model", parts=[
        types.Part(function_call=types.FunctionCall(name=name, args=args))]))


def _text(t):
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=t)]))


def test_pipeline_retries_until_fit(monkeypatch):
    fake = FakeLlm()
    FakeLlm.calls = 0
    monkeypatch.setattr(agent_mod.designer, "model", fake)
    monkeypatch.setattr(agent_mod.formatter, "model", fake)
    monkeypatch.setattr(agent_mod, "classify_request", lambda t, w=None: GuardrailVerdict(allowed=True, reason=""))

    req = DesignRequest(room=Room(width_in=120, length_in=120, ceiling_in=144,
                                  openings=[Opening(kind="door", wall="south", offset_in=6, width_in=32)]),
                        wants=["sofa"], style="cozy", budget=1000)
    result = asyncio.run(pipeline.design_room(req))
    assert result.ok, (result.rejections, result.enforcement and result.enforcement.errors)
    assert result.rounds == 2
    assert any("sticks out" in e for e in result.rejections[0])


def test_input_guardrail_blocks(monkeypatch):
    fake = FakeLlm()
    monkeypatch.setattr(agent_mod.designer, "model", fake)
    monkeypatch.setattr(agent_mod.formatter, "model", fake)
    monkeypatch.setattr(agent_mod, "classify_request",
                        lambda t, w=None: GuardrailVerdict(allowed=False, reason="off-topic"))
    req = DesignRequest(room=Room(width_in=120, length_in=120, ceiling_in=144),
                        notes="write my essay")
    result = asyncio.run(pipeline.design_room(req))
    assert result.blocked_reason == "off-topic"
