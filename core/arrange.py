"""Turns a high-level arrangement ("sofa against the north wall, coffee table in
front of it, rug centered on the table") into exact coordinates.

Why: the eval run showed the LLM needed up to 20 check_layout attempts when it had
to guess raw x/y numbers. Now the agent decides WHAT goes WHERE and this code does
the arithmetic (and slides items along a wall to dodge doors and other furniture).

Each request is a dict:
  item_id   catalog id or "owned:<name>"                         (required)
  anchor    "wall" | "front_of" | "beside" | "centered_on" | "center" | "exact"
  wall      "north" | "south" | "east" | "west"                  (anchor=wall)
  along     "auto" (default) | "start" | "center" | "end" | number of inches from
            the wall's start (west end of north/south walls, south end of east/west)
  target    item_id placed EARLIER in the list                   (front_of/beside/centered_on)
  gap_in    distance from the wall (anchor=wall, default 0) or from the target
            (front_of: default 16, beside: default 1)
  side      "start" | "end" | "auto" (beside only)
  x_in, y_in, rotation                                           (anchor=exact)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .checker import SOFT_ITEMS, WALL_ITEMS, Box, door_swing_box, lookup_item, overlaps
from .models import OwnedItem, Room

STEP_IN = 2.0
WALLS = ("north", "south", "east", "west")


@dataclass
class _Placed:
    box: Box
    rotation: int
    wall: Optional[str]  # the wall it backs onto (its front faces away from this wall)


def _wall_length(room: Room, wall: str) -> float:
    return room.width_in if wall in ("north", "south") else room.length_in


def _box_on_wall(room: Room, info, wall: str, along: float, gap: float) -> tuple[Box, int]:
    """Back of the item against `wall`, its width running along the wall."""
    w, d = info.w, info.d
    if wall == "north":
        return Box(info.item_id, info.label, info.category, along, room.length_in - d - gap, w, d, info.h), 0
    if wall == "south":
        return Box(info.item_id, info.label, info.category, along, gap, w, d, info.h), 180
    if wall == "east":
        return Box(info.item_id, info.label, info.category, room.width_in - d - gap, along, d, w, info.h), 90
    return Box(info.item_id, info.label, info.category, gap, along, d, w, info.h), 270


def _blocked(box: Box, placed: list[_Placed], swings: list[Box]) -> bool:
    if box.category in SOFT_ITEMS:
        return False
    if any(overlaps(box, s) for s in swings):
        return True
    return any(p.box.category not in SOFT_ITEMS and overlaps(box, p.box) for p in placed)


def _inside(room: Room, b: Box) -> bool:
    return b.x >= -0.5 and b.y >= -0.5 and b.x2 <= room.width_in + 0.5 and b.y2 <= room.length_in + 0.5


def arrange(room: Room, requests: list[dict], catalog, owned: list[OwnedItem]) -> tuple[list[dict], list[str]]:
    """Returns (placements as dicts for check_layout, problems found while placing)."""
    placed: dict[str, _Placed] = {}
    out: list[dict] = []
    problems: list[str] = []
    swings = [door_swing_box(room, d) for d in room.doors]

    for req in requests:
        item_id = str(req.get("item_id", "")).strip()
        info = lookup_item(item_id, catalog, owned)
        if info is None:
            problems.append(f"Unknown item id '{item_id}'.")
            continue
        if info.category in WALL_ITEMS:  # TVs, art, table lamps aren't placed on the floor
            continue

        anchor = str(req.get("anchor", "wall")).lower()
        others = list(placed.values())
        box, rot, wall = None, 0, None

        if anchor == "exact":
            rot = int(req.get("rotation", 0)) % 360
            w, d = (info.w, info.d) if rot % 180 == 0 else (info.d, info.w)
            box = Box(info.item_id, info.label, info.category, float(req.get("x_in", 0)),
                      float(req.get("y_in", 0)), w, d, info.h)

        elif anchor == "wall":
            wall = str(req.get("wall", "")).lower()
            if wall not in WALLS:
                problems.append(f"{info.label}: anchor 'wall' needs wall = north/south/east/west.")
                continue
            gap = float(req.get("gap_in", 0) or 0)
            span = _wall_length(room, wall) - info.w
            if span < 0:
                problems.append(f"{info.label} ({info.w:g}\" wide) is longer than the {wall} wall "
                                f"({_wall_length(room, wall):g}\"). Use a smaller item or another wall.")
                continue
            along = req.get("along", "auto")
            if isinstance(along, (int, float)) or str(along).replace(".", "", 1).isdigit():
                candidates = [min(max(float(along), 0.0), span)]
            elif along == "start":
                candidates = [0.0]
            elif along == "end":
                candidates = [span]
            elif along == "center":
                candidates = [span / 2]
            else:  # auto: centre first, then outward, first spot that's free
                mid = span / 2
                steps = int(span // STEP_IN) + 1
                candidates = sorted({min(max(mid + s * STEP_IN * k, 0.0), span)
                                     for k in range(steps + 1) for s in (1, -1)},
                                    key=lambda a: abs(a - mid))
            for a in candidates:
                box, rot = _box_on_wall(room, info, wall, a, gap)
                if not _blocked(box, others, swings):
                    break
            else:
                problems.append(f"No free spot for {info.label} on the {wall} wall "
                                f"(door or other furniture in the way).")

        elif anchor in ("front_of", "beside", "centered_on"):
            target_id = str(req.get("target", ""))
            t = placed.get(target_id)
            if t is None:
                problems.append(f"{info.label}: target '{target_id}' must be placed earlier in the list.")
                continue
            tb = t.box
            if anchor == "centered_on":
                along_x = t.wall in (None, "north", "south")
                w, d = (info.w, info.d) if along_x else (info.d, info.w)
                rot = 0 if along_x else 90
                cx, cy = tb.x + tb.w / 2, tb.y + tb.d / 2
                x = min(max(cx - w / 2, 0.0), max(room.width_in - w, 0.0))
                y = min(max(cy - d / 2, 0.0), max(room.length_in - d, 0.0))
                box = Box(info.item_id, info.label, info.category, x, y, w, d, info.h)
            elif t.wall is None:
                problems.append(f"{info.label}: '{anchor}' needs a target placed against a wall.")
                continue
            elif anchor == "front_of":
                gap = float(req.get("gap_in", 16) or 16)
                if t.wall in ("north", "south"):
                    x = tb.x + tb.w / 2 - info.w / 2
                    y = tb.y - gap - info.d if t.wall == "north" else tb.y2 + gap
                    box = Box(info.item_id, info.label, info.category, x, y, info.w, info.d, info.h)
                    rot = 0 if t.wall == "north" else 180
                else:
                    y = tb.y + tb.d / 2 - info.w / 2
                    x = tb.x - gap - info.d if t.wall == "east" else tb.x2 + gap
                    box = Box(info.item_id, info.label, info.category, x, y, info.d, info.w, info.h)
                    rot = 90 if t.wall == "east" else 270
            else:  # beside: same wall, next to the target
                gap = float(req.get("gap_in", 1) or 1)
                side = str(req.get("side", "auto")).lower()
                along_start = tb.x if t.wall in ("north", "south") else tb.y
                along_end = (tb.x2 if t.wall in ("north", "south") else tb.y2)
                options = {"end": along_end + gap, "start": along_start - gap - info.w}
                order = [side] if side in options else ["end", "start"]
                for s in order:
                    box, rot = _box_on_wall(room, info, t.wall, options[s], 0)
                    if _inside(room, box) and not _blocked(box, others, swings):
                        break
                else:
                    problems.append(f"No room beside {tb.label} for {info.label}.")
            wall = t.wall if anchor != "centered_on" else None

        elif anchor == "center":
            rot = int(req.get("rotation", 0)) % 180
            w, d = (info.w, info.d) if rot == 0 else (info.d, info.w)
            box = Box(info.item_id, info.label, info.category, (room.width_in - w) / 2,
                      (room.length_in - d) / 2, w, d, info.h)
        else:
            problems.append(f"{info.label}: unknown anchor '{anchor}'.")
            continue

        if box is None:
            continue
        if not _inside(room, box):
            problems.append(f"{info.label} doesn't fit there; it would stick out of the room.")
        placed[item_id] = _Placed(box, rot, wall)
        out.append({"item_id": item_id, "x_in": round(box.x * 2) / 2, "y_in": round(box.y * 2) / 2,
                    "rotation": rot})
    return out, problems
