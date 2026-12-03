"""ADK agent definition.

root_agent = SequentialAgent(designer -> formatter)
  * designer: has the tools, does the search / place / check loop.
    Its before_model_callback is the INPUT guardrail.
  * formatter: no tools, output_schema=DesignPlan (STRUCTURED OUTPUT).
The OUTPUT guardrail (core.guardrails.enforce_plan) runs in pipeline.py.

`adk web` from the repo root also picks this up for debugging.
"""
from __future__ import annotations

import os
from typing import Optional

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from core.guardrails import classify_request
from core.models import DesignPlan

from .prompts import DESIGNER_PROMPT, FORMATTER_PROMPT
from .tools import check_layout, get_room_brief, search_catalog, try_arrangement

MODEL = os.getenv("MODEL", "gemini-3.8-flash")
# Less "thinking" per call = much faster agent loop. Set to "" to use the model default.
THINKING_LEVEL = os.getenv("DESIGNER_THINKING_LEVEL", "low").strip().upper()


def _gen_config():
    if not THINKING_LEVEL:
        return None
    return types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel(THINKING_LEVEL)))


def input_guardrail(callback_context: CallbackContext, llm_request: LlmRequest) -> Optional[LlmResponse]:
    """Runs once per session before the first model call. Blocks off-topic or
    prompt-injection requests in the user's free-text notes."""
    state = callback_context.state
    if state.get("input_checked"):
        return None
    state["input_checked"] = True
    text = f"{state.get('style', '')}\n{state.get('notes', '')}".strip()
    if not text:
        return None
    verdict = classify_request(text, state.get("wants", []))
    if verdict.allowed:
        return None
    state["blocked"] = verdict.reason
    return LlmResponse(content=types.Content(
        role="model", parts=[types.Part(text=f"BLOCKED: {verdict.reason}")]))


def skip_if_blocked(callback_context: CallbackContext) -> Optional[types.Content]:
    reason = callback_context.state.get("blocked")
    if reason:
        # Must still be valid DesignPlan JSON because of output_schema.
        empty = DesignPlan(summary="", placements=[], accessories=[], notes=f"Blocked: {reason}")
        return types.Content(role="model", parts=[types.Part(text=empty.model_dump_json())])
    return None


designer = LlmAgent(
    name="designer",
    model=MODEL,
    description="Searches the catalog, places furniture and checks the fit.",
    instruction=DESIGNER_PROMPT,
    tools=[get_room_brief, search_catalog, try_arrangement, check_layout],
    generate_content_config=_gen_config(),
    before_model_callback=input_guardrail,
    output_key="draft",
)

formatter = LlmAgent(
    name="formatter",
    model=MODEL,
    description="Turns the designer's answer into a DesignPlan.",
    instruction=FORMATTER_PROMPT,
    output_schema=DesignPlan,
    output_key="plan",
    include_contents="none",
    generate_content_config=_gen_config(),
    before_agent_callback=skip_if_blocked,
)

root_agent = SequentialAgent(name="room_designer", sub_agents=[designer, formatter])
