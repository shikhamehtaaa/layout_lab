"""Runs the agent for one design request and enforces the output guardrail.

Flow: input checks -> agent run -> enforce_plan -> (if rejected) send the
errors back to the agent and retry, up to MAX_ROUNDS.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from core.catalog import get_catalog
from core.guardrails import EnforceResult, check_room_input, enforce_plan
from core.models import DesignPlan, DesignRequest, PlannedItem
from room_agent.agent import root_agent

APP_NAME = "fits"
MAX_ROUNDS = 3
# Graders wait 5 minutes; stop the agent before that and return the best layout found.
TIME_BUDGET_S = float(os.getenv("TIME_BUDGET_S", "240"))


@dataclass
class DesignResult:
    ok: bool
    plan: Optional[DesignPlan] = None
    enforcement: Optional[EnforceResult] = None
    input_errors: list[str] = field(default_factory=list)
    blocked_reason: str = ""
    rounds: int = 0
    rejections: list[list[str]] = field(default_factory=list)  # handy for your Risks section
    # Usage stats (agent model calls only; guardrail + embedding calls not included)
    timed_out: bool = False
    model_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    tool_calls: dict[str, int] = field(default_factory=dict)


def _first_message(req: DesignRequest) -> str:
    return (
        "Design my room. Start by calling get_room_brief.\n"
        f"Wanted: {', '.join(req.wants) or 'whatever makes sense'}.\n"
        f"Style: {req.style or 'no preference'}.\n"
        f"Budget: {'$' + format(req.budget, ',.0f') if req.budget else 'no limit'}.\n"
        f"Extra notes: {req.notes or 'none'}"
    )


async def _run_once(runner: Runner, user_id: str, session_id: str, text: str,
                    result: "DesignResult") -> None:
    msg = types.Content(role="user", parts=[types.Part(text=text)])
    async for event in runner.run_async(user_id=user_id, session_id=session_id, new_message=msg):
        usage = getattr(event, "usage_metadata", None)
        if usage is not None:
            result.model_calls += 1
            result.tokens_in += usage.prompt_token_count or 0
            result.tokens_out += (usage.candidates_token_count or 0) + (getattr(usage, "thoughts_token_count", 0) or 0)
        for call in event.get_function_calls() or []:
            result.tool_calls[call.name] = result.tool_calls.get(call.name, 0) + 1


def _parse_plan(raw) -> DesignPlan:
    if isinstance(raw, DesignPlan):
        return raw
    if isinstance(raw, str):
        raw = json.loads(raw)
    return DesignPlan.model_validate(raw)


def _best_so_far(state: dict, req: DesignRequest, catalog, result: "DesignResult") -> "DesignResult":
    """Time ran out: turn the best layout the agent tried into a plan and check it."""
    best = state.get("best_layout")
    if not best or not best.get("placements"):
        return result
    plan = DesignPlan(
        summary="Time limit reached, so this is the best layout the agent had found so far.",
        placements=[PlannedItem(item_id=p["item_id"], x_in=p["x_in"], y_in=p["y_in"],
                                rotation=p.get("rotation", 0), reason="") for p in best["placements"]],
        accessories=[], notes="Stopped early to stay within the time limit; accessories were not chosen.",
    )
    enforcement = enforce_plan(plan, req, catalog)
    result.plan, result.enforcement, result.ok = plan, enforcement, enforcement.ok
    return result


async def design_room(req: DesignRequest) -> DesignResult:
    input_errors = check_room_input(req)
    if input_errors:
        return DesignResult(ok=False, input_errors=input_errors)

    sessions = InMemorySessionService()
    runner = Runner(agent=root_agent, app_name=APP_NAME, session_service=sessions)
    user_id = "web-user"
    session = await sessions.create_session(
        app_name=APP_NAME, user_id=user_id, session_id=str(uuid.uuid4()),
        state={
            "room": req.room.model_dump(),
            "owned": [o.model_dump() for o in req.owned],
            "wants": req.wants,
            "style": req.style,
            "budget": req.budget,
            "notes": req.notes,
        },
    )

    catalog = get_catalog()
    message = _first_message(req)
    result = DesignResult(ok=False)
    started = time.monotonic()
    for round_no in range(1, MAX_ROUNDS + 1):
        result.rounds = round_no
        remaining = TIME_BUDGET_S - (time.monotonic() - started)
        if remaining < 15:
            break
        try:
            await asyncio.wait_for(_run_once(runner, user_id, session.id, message, result), remaining)
        except asyncio.TimeoutError:
            result.timed_out = True
            state = (await sessions.get_session(app_name=APP_NAME, user_id=user_id,
                                                session_id=session.id)).state
            return _best_so_far(state, req, catalog, result)
        state = (await sessions.get_session(app_name=APP_NAME, user_id=user_id,
                                            session_id=session.id)).state
        if state.get("blocked"):
            result.blocked_reason = state["blocked"]
            return result

        try:
            plan = _parse_plan(state.get("plan"))
        except Exception as e:  # noqa: BLE001
            message = f"Your last answer could not be parsed ({e}). Give the full layout again."
            result.rejections.append([f"unparseable plan: {e}"])
            continue

        enforcement = enforce_plan(plan, req, catalog)
        result.plan, result.enforcement = plan, enforcement
        if enforcement.ok:
            result.ok = True
            return result

        # OUTPUT GUARDRAIL: send the problems back and let the agent revise.
        result.rejections.append(enforcement.errors)
        message = ("The fit checker rejected your plan:\n- " + "\n- ".join(enforcement.errors)
                   + "\nFix every problem, re-run check_layout, and give the full answer again.")
    return result
