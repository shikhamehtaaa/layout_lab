"""Function tools the designer agent can call. ADK builds the tool schema from
the type hints and docstrings, so keep both accurate. Avoid default values on
parameters; Gemini function declarations do not handle them well.
"""
from __future__ import annotations

from google.adk.tools.tool_context import ToolContext

from core.budget import size_budget
from core.catalog import get_catalog
from core.checker import check_layout as run_check
from core.checker import resolve_placements
from core.embeddings import embed
from core.models import OwnedItem, Placement, Room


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
    }


def search_catalog(query: str, category: str, max_width_in: float, max_depth_in: float,
                   max_price: float, top_k: int) -> dict:
    """Searches the furniture catalog. Filters by category and maximum width, depth and
    price (use 0 for no limit), then ranks by how well each product matches the style query.

    Args:
        query: Style description, e.g. "warm mid-century walnut, cozy".
        category: One of the catalog categories, e.g. "sofa", "rug", "tv_stand".
        max_width_in: Maximum width in inches, 0 for no limit.
        max_depth_in: Maximum depth in inches, 0 for no limit.
        max_price: Maximum price in dollars, 0 for no limit.
        top_k: How many results to return (3 to 8 is sensible).
    """
    return get_catalog().search(query, category, max_width_in, max_depth_in, max_price,
                                int(top_k) or 5, embed_fn=embed)


def check_layout(placements: list[dict], tool_context: ToolContext) -> dict:
    """Checks whether a layout physically fits: inside the room, no overlaps, doors can open,
    the entrance is clear, items reachable by a walkway, plus design warnings.

    Args:
        placements: List of objects with keys item_id (catalog id or "owned:<name>"),
            x_in, y_in (south-west corner in inches) and rotation (0, 90, 180 or 270).
    """
    room, owned = _room(tool_context)
    try:
        parsed = [Placement.model_validate(p) for p in placements]
    except Exception as e:  # noqa: BLE001 - report bad input back to the model
        return {"ok": False, "errors": [f"Bad placement format: {e}"], "warnings": []}
    boxes, errors = resolve_placements(parsed, get_catalog(), owned)
    result = run_check(room, boxes)
    result.errors = errors + result.errors
    result.ok = not result.errors
    tool_context.state["last_check"] = result.to_dict()
    return result.to_dict()
