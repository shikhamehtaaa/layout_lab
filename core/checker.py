"""Deterministic fit checker. No LLM in here: this is the source of truth for
whether a layout physically works. The agent calls it as a tool, and the
output guardrail calls it again before anything reaches the user.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Optional

from .models import OwnedItem, Opening, Placement, Product, Room
from .standards import clearance

MIN_PATH_IN = 24          # narrowest walkable path
GRID_IN = 2               # resolution of the walkway grid
TOLERANCE_IN = 0.5        # touching is fine, overlapping is not

WALL_ITEMS = {"tv", "wall_art", "table_lamp", "book"}  # not placed on the floor
SOFT_ITEMS = {"rug"}                                     # furniture may sit on these


@dataclass
class Box:
    item_id: str
    label: str
    category: str
    x: float
    y: float
    w: float
    d: float
    h: float

    @property
    def x2(self) -> float:
        return self.x + self.w

    @property
    def y2(self) -> float:
        return self.y + self.d


@dataclass
class CheckResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ItemInfo:
    item_id: str
    label: str
    category: str
    w: float
    d: float
    h: float
    price: Optional[float]
    url: str
    owned: bool
    diagonal_in: Optional[float] = None
    price_estimated: bool = False


# --------------------------------------------------------------------------
# Resolving ids to physical items
# --------------------------------------------------------------------------

def lookup_item(item_id: str, catalog, owned: list[OwnedItem]) -> Optional[ItemInfo]:
    if item_id.startswith("owned:"):
        name = item_id[len("owned:"):].strip().lower()
        for o in owned:
            if o.name.strip().lower() == name:
                return ItemInfo(item_id, o.name, o.category, o.width_in, o.depth_in,
                                o.height_in, 0.0, "", True)
        return None
    p: Optional[Product] = catalog.get(item_id)
    if p is None:
        return None
    return ItemInfo(p.id, p.name, p.category, p.width_in, p.depth_in, p.height_in,
                    p.price, p.url, False, p.diagonal_in, p.price_source == "synthetic")


def resolve_placements(placements: list[Placement], catalog, owned: list[OwnedItem]
                       ) -> tuple[list[Box], list[str]]:
    """Turn placements into boxes on the floor. Wall items are skipped."""
    boxes, errors = [], []
    for p in placements:
        info = lookup_item(p.item_id, catalog, owned)
        if info is None:
            errors.append(f"Unknown item id '{p.item_id}'. Use ids from search_catalog "
                          f"or 'owned:<name>'.")
            continue
        if info.category in WALL_ITEMS:
            continue
        if p.rotation % 360 not in (0, 90, 180, 270):
            errors.append(f"{info.label}: rotation must be 0, 90, 180 or 270.")
            continue
        w, d = (info.w, info.d) if p.rotation % 180 == 0 else (info.d, info.w)
        boxes.append(Box(info.item_id, info.label, info.category, p.x_in, p.y_in, w, d, info.h))
    return boxes, errors


# --------------------------------------------------------------------------
# Geometry helpers
# --------------------------------------------------------------------------

def overlaps(a: Box, b: Box, tol: float = TOLERANCE_IN) -> bool:
    return a.x < b.x2 - tol and b.x < a.x2 - tol and a.y < b.y2 - tol and b.y < a.y2 - tol


def gap(a: Box, b: Box) -> float:
    dx = max(0.0, b.x - a.x2, a.x - b.x2)
    dy = max(0.0, b.y - a.y2, a.y - b.y2)
    return math.hypot(dx, dy)


def door_swing_box(room: Room, door: Opening) -> Box:
    """Square area a door sweeps when it opens inward."""
    s = door.width_in
    if door.wall == "south":
        x, y = door.offset_in, 0.0
    elif door.wall == "north":
        x, y = door.offset_in, room.length_in - s
    elif door.wall == "west":
        x, y = 0.0, door.offset_in
    else:  # east
        x, y = room.width_in - s, door.offset_in
    return Box("door", "door swing", "door", x, y, s, s, 0)


def _near_wall_span(room: Room, b: Box, op: Opening, within: float = 6.0) -> bool:
    lo, hi = op.offset_in, op.offset_in + op.width_in
    if op.wall == "south":
        return b.y <= within and b.x < hi and b.x2 > lo
    if op.wall == "north":
        return b.y2 >= room.length_in - within and b.x < hi and b.x2 > lo
    if op.wall == "west":
        return b.x <= within and b.y < hi and b.y2 > lo
    return b.x2 >= room.width_in - within and b.y < hi and b.y2 > lo


# --------------------------------------------------------------------------
# Walkway check: can a person get from the door to every piece?
# --------------------------------------------------------------------------

def _reachability(room: Room, boxes: list[Box]) -> tuple[Optional[str], list[str]]:
    door = room.doors[0] if room.doors else None
    if door is None:
        return None, ["No door given, so walkways were not checked."]

    r = MIN_PATH_IN / 2  # a person's centre must stay this far from obstacles
    nx, ny = int(room.width_in // GRID_IN), int(room.length_in // GRID_IN)
    solid = [b for b in boxes if b.category not in SOFT_ITEMS]

    def free(i: int, j: int) -> bool:
        cx, cy = (i + 0.5) * GRID_IN, (j + 0.5) * GRID_IN
        if cx < r or cy < r or cx > room.width_in - r or cy > room.length_in - r:
            return False
        return not any(b.x - r < cx < b.x2 + r and b.y - r < cy < b.y2 + r for b in solid)

    mid = door.offset_in + door.width_in / 2
    start_xy = {
        "south": (mid, r + 1), "north": (mid, room.length_in - r - 1),
        "west": (r + 1, mid), "east": (room.width_in - r - 1, mid),
    }[door.wall]
    si = min(max(int(start_xy[0] // GRID_IN), 0), nx - 1)
    sj = min(max(int(start_xy[1] // GRID_IN), 0), ny - 1)
    if not free(si, sj):
        return "The entrance is blocked: there is no room to step in through the door.", []

    seen = {(si, sj)}
    queue = deque([(si, sj)])
    while queue:
        i, j = queue.popleft()
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (i + di, j + dj)
            if 0 <= n[0] < nx and 0 <= n[1] < ny and n not in seen and free(*n):
                seen.add(n)
                queue.append(n)

    warnings = []
    reach = r + 2 * GRID_IN + 2
    centres = [((i + 0.5) * GRID_IN, (j + 0.5) * GRID_IN) for i, j in seen]
    for b in solid:
        best = min((math.hypot(max(0.0, b.x - cx, cx - b.x2), max(0.0, b.y - cy, cy - b.y2))
                    for cx, cy in centres), default=math.inf)
        if best > reach:
            warnings.append(f"{b.label} can't be reached with a {MIN_PATH_IN}\" walkway from the door.")
    return None, warnings


# --------------------------------------------------------------------------
# Main entry point
# --------------------------------------------------------------------------

def check_layout(room: Room, boxes: list[Box]) -> CheckResult:
    errors: list[str] = []
    warnings: list[str] = []

    for b in boxes:
        if (b.x < -TOLERANCE_IN or b.y < -TOLERANCE_IN or b.x2 > room.width_in + TOLERANCE_IN
                or b.y2 > room.length_in + TOLERANCE_IN):
            errors.append(f"{b.label} sticks out of the room (spans x {b.x:.0f}-{b.x2:.0f}, "
                          f"y {b.y:.0f}-{b.y2:.0f}; room is {room.width_in:.0f} x {room.length_in:.0f}).")
        if b.h > room.ceiling_in:
            errors.append(f"{b.label} is {b.h:.0f}\" tall but the ceiling is {room.ceiling_in:.0f}\".")

    solid = [b for b in boxes if b.category not in SOFT_ITEMS]
    for i, a in enumerate(solid):
        for b in solid[i + 1:]:
            if overlaps(a, b):
                errors.append(f"{a.label} overlaps {b.label}.")

    for door in room.doors:
        swing = door_swing_box(room, door)
        for b in solid:
            if overlaps(b, swing):
                errors.append(f"{b.label} blocks the door from opening ({door.wall} wall).")

    for win in room.windows:
        for b in solid:
            if b.h > win.sill_height_in and _near_wall_span(room, b, win):
                warnings.append(f"{b.label} is taller than the window sill and partly blocks "
                                f"the {win.wall} window.")

    for rug in (b for b in boxes if b.category == "rug"):
        border = min(rug.x, rug.y, room.width_in - rug.x2, room.length_in - rug.y2)
        if border < 6:
            warnings.append(f"{rug.label} leaves only {max(border, 0):.0f}\" of floor at the edge; "
                            f"6-18\" usually looks better.")

    # Poché clearances: pieces should either touch (grouped) or leave enough room between.
    for i, a in enumerate(solid):
        for b in solid[i + 1:]:
            g = gap(a, b)
            need = min(clearance(a.category), clearance(b.category))
            if 2 < g < need:
                warnings.append(f"Only {g:.0f}\" between {a.label} and {b.label}; "
                                f"Poché recommends at least {need:.0f}\".")

    sofas = [b for b in boxes if b.category == "sofa"]
    for t in (b for b in boxes if b.category == "coffee_table"):
        if sofas:
            g = min(gap(t, s) for s in sofas)
            if g > 20:
                warnings.append(f"{t.label} is {g:.0f}\" from the sofa; 14-18\" keeps it within reach.")

    blocked, reach_warnings = _reachability(room, boxes)
    if blocked:
        errors.append(blocked)
    warnings.extend(reach_warnings)

    return CheckResult(ok=not errors, errors=errors, warnings=warnings)
