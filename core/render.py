"""Architectural-style floor plan rendering with matplotlib."""
from __future__ import annotations

import math

import matplotlib
matplotlib.use("Agg")

import matplotlib.patches as patches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from .checker import Box  # noqa: E402
from .models import Room  # noqa: E402


INK = "#242424"
MUTED = "#777777"
WALL = "#222222"


def _wall_segments(ax, wall: str, start: float, end: float, width: float,
                   length: float, openings: list, offset: float = 0.0) -> None:
    """Draw one wall line, leaving gaps for doors/windows."""
    intervals = []
    for op in openings:
        if op.wall == wall:
            a = max(start, float(op.offset_in))
            b = min(end, float(op.offset_in) + float(op.width_in))
            if b > a:
                intervals.append((a, b))
    intervals.sort()

    cursor = start
    for a, b in intervals:
        if a > cursor:
            _wall_line(ax, wall, cursor, a, width, length, offset)
        cursor = max(cursor, b)
    if cursor < end:
        _wall_line(ax, wall, cursor, end, width, length, offset)


def _wall_line(ax, wall: str, a: float, b: float, width: float,
               length: float, offset: float) -> None:
    if wall == "south":
        ax.plot([a, b], [offset, offset], color=WALL, lw=1.6, solid_capstyle="butt")
    elif wall == "north":
        ax.plot([a, b], [length - offset, length - offset], color=WALL, lw=1.6,
                solid_capstyle="butt")
    elif wall == "west":
        ax.plot([offset, offset], [a, b], color=WALL, lw=1.6, solid_capstyle="butt")
    else:
        ax.plot([width - offset, width - offset], [a, b], color=WALL, lw=1.6,
                solid_capstyle="butt")


def _draw_walls(ax, room: Room) -> None:
    w, h = float(room.width_in), float(room.length_in)
    openings = list(room.openings)

    # Two fine parallel strokes give the walls an architectural-plan appearance.
    for wall, end in (("south", w), ("north", w), ("west", h), ("east", h)):
        _wall_segments(ax, wall, 0, end, w, h, openings, offset=0)
        _wall_segments(ax, wall, 0, end, w, h, openings, offset=2.0)

    for op in openings:
        a = float(op.offset_in)
        b = a + float(op.width_in)
        if op.kind == "window":
            if op.wall == "south":
                y = 1.0
                ax.plot([a, b], [y, y], color=INK, lw=1.2)
                ax.plot([a, b], [y + 1.1, y + 1.1], color=INK, lw=1.2)
            elif op.wall == "north":
                y = h - 1.0
                ax.plot([a, b], [y, y], color=INK, lw=1.2)
                ax.plot([a, b], [y - 1.1, y - 1.1], color=INK, lw=1.2)
            elif op.wall == "west":
                x = 1.0
                ax.plot([x, x], [a, b], color=INK, lw=1.2)
                ax.plot([x + 1.1, x + 1.1], [a, b], color=INK, lw=1.2)
            else:
                x = w - 1.0
                ax.plot([x, x], [a, b], color=INK, lw=1.2)
                ax.plot([x - 1.1, x - 1.1], [a, b], color=INK, lw=1.2)
        else:
            _draw_door(ax, op.wall, a, float(op.width_in), w, h)


def _draw_door(ax, wall: str, offset: float, door_width: float,
               room_width: float, room_length: float) -> None:
    """Draw a conventional door leaf and quarter-circle swing, opening inward."""
    r = door_width
    if wall == "south":
        hinge = (offset, 2.0)
        ax.plot([hinge[0], hinge[0]], [hinge[1], hinge[1] + r], color=INK, lw=1.0)
        ax.add_patch(patches.Arc((hinge[0], hinge[1]), 2*r, 2*r,
                                 theta1=0, theta2=90, color=MUTED, lw=0.9))
    elif wall == "north":
        hinge = (offset, room_length - 2.0)
        ax.plot([hinge[0], hinge[0]], [hinge[1], hinge[1] - r], color=INK, lw=1.0)
        ax.add_patch(patches.Arc((hinge[0], hinge[1]), 2*r, 2*r,
                                 theta1=270, theta2=360, color=MUTED, lw=0.9))
    elif wall == "west":
        hinge = (2.0, offset)
        ax.plot([hinge[0], hinge[0] + r], [hinge[1], hinge[1]], color=INK, lw=1.0)
        ax.add_patch(patches.Arc((hinge[0], hinge[1]), 2*r, 2*r,
                                 theta1=0, theta2=90, color=MUTED, lw=0.9))
    else:
        hinge = (room_width - 2.0, offset)
        ax.plot([hinge[0], hinge[0] - r], [hinge[1], hinge[1]], color=INK, lw=1.0)
        ax.add_patch(patches.Arc((hinge[0], hinge[1]), 2*r, 2*r,
                                 theta1=90, theta2=180, color=MUTED, lw=0.9))


def _label(ax, b: Box, fontsize: float = 6.5) -> None:
    name = (b.label or b.category.replace("_", " ")).strip()
    # Keep labels compact so long product names do not run into neighboring objects.
    if len(name) > 24:
        name = name[:22].rstrip() + "…"
    ax.text(b.x + b.w / 2, b.y + b.d / 2, name,
            ha="center", va="center", fontsize=fontsize, color=INK,
            wrap=True, linespacing=1.0, zorder=20,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.72,
                  "pad": 1.0})


def _draw_sofa(ax, b: Box) -> None:
    x, y, w, d = b.x, b.y, b.w, b.d
    ax.add_patch(patches.FancyBboxPatch((x, y), w, d,
                 boxstyle="round,pad=0.5,rounding_size=2.5",
                 fill=False, edgecolor=INK, lw=1.0, zorder=8))
    # Sofa back and seat divisions follow the long axis.
    if w >= d:
        back = max(4, d * 0.22)
        ax.plot([x + 2, x + w - 2], [y + d - back, y + d - back],
                color=INK, lw=0.8, zorder=9)
        n = max(2, min(4, round(w / 24)))
        for i in range(1, n):
            xx = x + w * i / n
            ax.plot([xx, xx], [y + 2, y + d - back - 1], color=INK, lw=0.65, zorder=9)
    else:
        back = max(4, w * 0.22)
        ax.plot([x + back, x + back], [y + 2, y + d - 2],
                color=INK, lw=0.8, zorder=9)
        n = max(2, min(4, round(d / 24)))
        for i in range(1, n):
            yy = y + d * i / n
            ax.plot([x + back + 1, x + w - 2], [yy, yy], color=INK, lw=0.65, zorder=9)
    _label(ax, b, 6)


def _draw_chair(ax, b: Box) -> None:
    x, y, w, d = b.x, b.y, b.w, b.d
    ax.add_patch(patches.FancyBboxPatch((x, y), w, d,
                 boxstyle="round,pad=0.5,rounding_size=3",
                 fill=False, edgecolor=INK, lw=1.0, zorder=8))
    inset = min(w, d) * 0.13
    ax.add_patch(patches.FancyBboxPatch((x + inset, y + inset),
                 max(1, w - 2*inset), max(1, d - 2*inset),
                 boxstyle="round,pad=0.2,rounding_size=2",
                 fill=False, edgecolor=INK, lw=0.7, zorder=9))
    _label(ax, b, 5.8)


def _draw_furniture(ax, b: Box) -> None:
    cat = (b.category or "").lower()
    x, y, w, d = float(b.x), float(b.y), float(b.w), float(b.d)
    if cat == "rug":
        ax.add_patch(patches.Rectangle((x, y), w, d, fill=False,
                     edgecolor="#777777", lw=0.8, linestyle=(0, (3, 2)), zorder=2))
        ax.add_patch(patches.Rectangle((x + 2, y + 2), max(0.1, w - 4),
                     max(0.1, d - 4), fill=False, edgecolor="#999999",
                     lw=0.45, zorder=2))
        return

    if cat == "sofa":
        _draw_sofa(ax, b)
        return
    if cat in {"armchair", "ottoman"}:
        _draw_chair(ax, b)
        return
    if cat in {"coffee_table", "side_table"}:
        ax.add_patch(patches.FancyBboxPatch((x, y), w, d,
                     boxstyle="round,pad=0.4,rounding_size=1.5",
                     fill=False, edgecolor=INK, lw=1.0, zorder=8))
        ax.add_patch(patches.Rectangle((x + 2, y + 2), max(0.1, w - 4),
                     max(0.1, d - 4), fill=False, edgecolor=INK,
                     lw=0.45, zorder=9))
        _label(ax, b, 6)
        return
    if cat in {"tv_stand", "bookshelf"}:
        ax.add_patch(patches.Rectangle((x, y), w, d, fill=False,
                     edgecolor=INK, lw=1.0, zorder=8))
        if w >= d:
            for i in range(1, max(2, min(5, round(w / 18)))):
                xx = x + w * i / max(2, min(5, round(w / 18)))
                ax.plot([xx, xx], [y + 1, y + d - 1], color=INK, lw=0.55, zorder=9)
        else:
            for i in range(1, max(2, min(5, round(d / 18)))):
                yy = y + d * i / max(2, min(5, round(d / 18)))
                ax.plot([x + 1, x + w - 1], [yy, yy], color=INK, lw=0.55, zorder=9)
        _label(ax, b, 5.8)
        return
    if cat == "floor_lamp":
        ax.add_patch(patches.Circle((x + w/2, y + d/2), radius=min(w, d) * 0.36,
                     fill=False, edgecolor=INK, lw=1.0, zorder=8))
        ax.plot([x + w/2 - 2, x + w/2 + 2], [y + d/2, y + d/2],
                color=INK, lw=0.7, zorder=9)
        return

    # Generic furniture: clean outline and a restrained inset detail.
    ax.add_patch(patches.Rectangle((x, y), w, d, fill=False,
                 edgecolor=INK, lw=1.0, zorder=8))
    ax.add_patch(patches.Rectangle((x + 2, y + 2), max(0.1, w - 4),
                 max(0.1, d - 4), fill=False, edgecolor=INK,
                 lw=0.45, zorder=9))
    _label(ax, b, 6)


def _dimension(ax, start, end, label: str, text_offset: float = 4.0) -> None:
    ax.annotate("", xy=end, xytext=start,
                arrowprops={"arrowstyle": "<->", "lw": 0.75, "color": INK,
                            "shrinkA": 0, "shrinkB": 0})
    mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    ax.text(mx, my + text_offset, label, ha="center", va="bottom",
            fontsize=9, color=INK,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5})


def _feet_inches(inches: float) -> str:
    feet = int(inches // 12)
    remainder = int(round(inches - feet * 12))
    if remainder == 12:
        feet += 1
        remainder = 0
    return f"{feet}'-{remainder:02d}\\\""


def render_floor_plan(room: Room, boxes: list[Box], title: str = "Floor plan"):
    """Render a clean monochrome, top-down architectural floor plan."""
    w, h = float(room.width_in), float(room.length_in)
    aspect = h / w if w else 1
    fig, ax = plt.subplots(figsize=(7.2, max(6.0, min(10.5, 7.2 * aspect))))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # Rugs are drawn first so the furniture outlines remain visible.
    for b in sorted(boxes, key=lambda item: 0 if item.category == "rug" else 1):
        _draw_furniture(ax, b)

    _draw_walls(ax, room)

    # Dimension strings sit outside the room, like a plan drawing.
    top_y = h + max(10, h * 0.08)
    right_x = w + max(10, w * 0.08)
    ax.plot([0, 0], [h + 2, top_y + 2], color=MUTED, lw=0.55)
    ax.plot([w, w], [h + 2, top_y + 2], color=MUTED, lw=0.55)
    _dimension(ax, (0, top_y), (w, top_y), _feet_inches(w), text_offset=1.5)

    ax.plot([w + 2, right_x + 2], [0, 0], color=MUTED, lw=0.55)
    ax.plot([w + 2, right_x + 2], [h, h], color=MUTED, lw=0.55)
    ax.annotate("", xy=(right_x, h), xytext=(right_x, 0),
                arrowprops={"arrowstyle": "<->", "lw": 0.75, "color": INK})
    ax.text(right_x + 2.5, h / 2, _feet_inches(h), rotation=90,
            ha="left", va="center", fontsize=9, color=INK,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5})

    ax.set_xlim(-max(8, w * 0.08), right_x + max(8, w * 0.08))
    ax.set_ylim(-max(8, h * 0.08), top_y + max(8, h * 0.08))
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")
    ax.set_title(title, fontsize=13, color=INK, pad=18, fontweight="normal")
    fig.subplots_adjust(left=0.04, right=0.94, bottom=0.04, top=0.91)
    return fig
