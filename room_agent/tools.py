"""Function tools the designer agent can call. ADK builds the tool schema from
the type hints and docstrings, so keep both accurate. Avoid default values on
parameters; Gemini function declarations do not handle them well.

Hard limits live here (not just in the prompt), because the eval run showed the
model ignoring "up to 6 attempts" and making 12-20 layout checks.
"""
from __future__ import annotations

import os

from google.adk.tools.tool_context import ToolContext

from core.arrange import arrange
from core.budget import size_budget
from core.catalog import get_catalog
from core.checker import check_layout as run_check
from core.checker import resolve_placements
from core.embeddings import embed
from core.models import OwnedItem, Placement, Room

MAX_LAYOUT_ATTEMPTS = int(os.getenv("MAX_LAYOUT_ATTEMPTS", "6"))
MAX_SEARCHES = int(os.getenv("MAX_SEARCHES", "10"))


def _room(tool_context: ToolContext) -> tuple[Room, list[OwnedItem]]:
    room = Room.model_validate(tool_context.state["room"])
    owned = [OwnedItem.model_validate(o) for o in tool_context.state.get("owned", [])]
    return room, owned


def get_room_brief(tool_context: ToolContext) -> dict:
    """Returns the room dimensions, doors and windows, the user's owned furniture,
    wanted categories, style, budget, and the maximum size allowed per furniture category.
    Call this before anything else."""
    room, owned = _room(tool_context)
    return {
        "room": room.model_dump(),
        "wants": tool_context.state.get("wants", []),
        "style": tool_context.state.get("style", ""),
        "budget_dollars": tool_context.state.get("budget", 0),
        "size_budget": size_budget(room, owned),
        "catalog_categories": get_catalog().categories(),
        "limits": {"searches": MAX_SEARCHES, "layout_attempts": MAX_LAYOUT_ATTEMPTS},
    }


def search_catalog(query: str, category: str, max_width_in: float, max_depth_in: float,
                   max_price: float, top_k: int, tool_context: ToolContext) -> dict:
    """Searches the furniture catalog. Filters by category and maximum width, depth and
    price (use 0 for no limit), then ranks by how well each product matches the style query.
    Search each category once; there is a limit on total searches.

    Args:
        query: Style description, e.g. "warm mid-century walnut, cozy".
        category: One of the catalog categories, e.g. "sofa", "rug", "tv_stand".
        max_width_in: Maximum width in inches, 0 for no limit.
        max_depth_in: Maximum depth in inches, 0 for no limit.
        max_price: Maximum price in dollars, 0 for no limit.
        top_k: How many results to return (3 to 5 is plenty).
    """
    used = tool_context.state.get("searches", 0)
    if used >= MAX_SEARCHES:
        return {"results": [], "message": f"Search limit ({MAX_SEARCHES}) reached. Use products you "
                                           f"already found, or leave the category out and say so in NOTES."}
    tool_context.state["searches"] = used + 1

    res = get_catalog().search(query, category, max_width_in, max_depth_in, max_price,
                               min(int(top_k) or 5, 5), embed_fn=embed)
    # Keep results small: every field here is re-sent to the model on every later call.
    res["results"] = [
        {"id": r["id"], "name": r["name"][:70], "category": r["category"],
         "w": r["width_in"], "d": r["depth_in"], "h": r["height_in"],
         "price": r["price"], "tags": ";".join(str(r.get("style_tags", "")).split(";")[:4]),
         **({"diagonal_in": r["diagonal_in"]} if "diagonal_in" in r else {})}
        for r in res["results"]
    ]
    res["searches_left"] = MAX_SEARCHES - used - 1
    return res


def _record(tool_context: ToolContext, placements: list[dict], result: dict) -> dict:
    """Count the attempt and remember the best layout so far (fewest errors)."""
    attempts = tool_context.state.get("layout_attempts", 0) + 1
    tool_context.state["layout_attempts"] = attempts
    tool_context.state["last_check"] = result
    best = tool_context.state.get("best_layout")
    if best is None or len(result["errors"]) <= best["n_errors"]:
        tool_context.state["best_layout"] = {"placements": placements, "n_errors": len(result["errors"])}
    result["attempts_left"] = MAX_LAYOUT_ATTEMPTS - attempts
    if result["attempts_left"] <= 0 and not result["ok"]:
        result["message"] = ("No attempts left. Finish now: list your best layout, leave out pieces "
                             "that don't fit, and explain in NOTES.")
    return result


def _out_of_attempts(tool_context: ToolContext) -> dict | None:
    if tool_context.state.get("layout_attempts", 0) >= MAX_LAYOUT_ATTEMPTS:
        best = tool_context.state.get("best_layout") or {}
        return {"ok": False, "stop": True, "best_placements": best.get("placements", []),
                "message": f"Layout attempt limit ({MAX_LAYOUT_ATTEMPTS}) reached. Finish now with "
                           f"best_placements; leave out what doesn't fit and explain in NOTES."}
    return None


def try_arrangement(arrangement: list[dict], tool_context: ToolContext) -> dict:
    """PREFERRED way to place furniture. Describe where each floor item goes and code
    computes exact coordinates, slides items along walls to avoid doors and other pieces,
    then runs the full fit check. Returns the computed placements plus ok/errors/warnings.

    Args:
        arrangement: Ordered list. Each object has item_id (catalog id or "owned:<name>") and
            anchor, one of:
              "wall": with wall ("north"/"south"/"east"/"west") and optional along
                      ("auto", "start", "center", "end", or inches from the wall's start)
              "front_of": with target (an item_id placed earlier) and optional gap_in (default 16)
              "beside": with target and optional side ("start"/"end")
              "centered_on": with target, e.g. a rug centered on the coffee table
              "center": middle of the room
    """
    stop = _out_of_attempts(tool_context)
    if stop:
        return stop
    room, owned = _room(tool_context)
    catalog = get_catalog()
    placements, problems = arrange(room, arrangement, catalog, owned)
    boxes, errors = resolve_placements([Placement.model_validate(p) for p in placements], catalog, owned)
    check = run_check(room, boxes)
    errors = problems + errors + check.errors
    result = {"ok": not errors, "errors": errors, "warnings": check.warnings, "placements": placements}
    return _record(tool_context, placements, result)


def check_layout(placements: list[dict], tool_context: ToolContext) -> dict:
    """Checks a layout given as exact coordinates. Prefer try_arrangement; use this only
    to fine-tune. Checks: inside the room, no overlaps, doors can open, entrance clear,
    items reachable by a walkway, plus design warnings.

    Args:
        placements: List of objects with keys item_id (catalog id or "owned:<name>"),
            x_in, y_in (south-west corner in inches) and rotation (0, 90, 180 or 270).
    """
    stop = _out_of_attempts(tool_context)
    if stop:
        return stop
    room, owned = _room(tool_context)
    try:
        parsed = [Placement.model_validate(p) for p in placements]
    except Exception as e:  # noqa: BLE001 - report bad input back to the model
        return {"ok": False, "errors": [f"Bad placement format: {e}"], "warnings": []}
    boxes, errors = resolve_placements(parsed, get_catalog(), owned)
    check = run_check(room, boxes)
    errors = errors + check.errors
    result = {"ok": not errors, "errors": errors, "warnings": check.warnings}
    return _record(tool_context, [p.model_dump() for p in parsed], result)
