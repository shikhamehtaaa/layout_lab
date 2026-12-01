"""Floor plan rendering with matplotlib (the 'generating charts' concept)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from .checker import Box  # noqa: E402
from .models import Room  # noqa: E402

COLORS = {
    "sofa": "#7a9e7e", "armchair": "#9bb59d", "coffee_table": "#c08552",
    "side_table": "#d4a373", "tv_stand": "#6b705c", "floor_lamp": "#e9c46a",
    "rug": "#e8dcc8", "bookshelf": "#8d6e63", "ottoman": "#b5838d",
}


def render_floor_plan(room: Room, boxes: list[Box], title: str = "Floor plan"):
    fig, ax = plt.subplots(figsize=(6, 6 * room.length_in / room.width_in if room.width_in else 6))
    ax.add_patch(patches.Rectangle((0, 0), room.width_in, room.length_in,
                                   fill=False, linewidth=3, edgecolor="#333"))

    for op in room.openings:
        a, b = op.offset_in, op.offset_in + op.width_in
        if op.wall == "south":
            seg = ((a, 0), (b, 0))
        elif op.wall == "north":
            seg = ((a, room.length_in), (b, room.length_in))
        elif op.wall == "west":
            seg = ((0, a), (0, b))
        else:
            seg = ((room.width_in, a), (room.width_in, b))
        (x1, y1), (x2, y2) = seg
        if op.kind == "window":
            ax.plot([x1, x2], [y1, y2], color="#4ea8de", linewidth=6, solid_capstyle="butt")
        else:
            ax.plot([x1, x2], [y1, y2], color="white", linewidth=5, solid_capstyle="butt")
            r = op.width_in
            theta = {"south": (0, 90), "north": (270, 360), "west": (0, 90), "east": (90, 180)}[op.wall]
            hinge = {"south": (a, 0), "north": (a, room.length_in),
                     "west": (0, a), "east": (room.width_in, a)}[op.wall]
            ax.add_patch(patches.Arc(hinge, 2 * r, 2 * r, theta1=theta[0], theta2=theta[1],
                                     linestyle="--", color="#999"))

    # Rugs first so furniture draws on top.
    for b in sorted(boxes, key=lambda b: 0 if b.category == "rug" else 1):
        ax.add_patch(patches.Rectangle((b.x, b.y), b.w, b.d, facecolor=COLORS.get(b.category, "#adb5bd"),
                                       edgecolor="#333", linewidth=1,
                                       alpha=0.6 if b.category == "rug" else 0.95))
        label = b.label if len(b.label) <= 22 else b.label[:20] + "…"
        if b.category == "rug":  # corner label so it doesn't collide with furniture on top
            ax.text(b.x + 2, b.y + 2, label, ha="left", va="bottom", fontsize=6, style="italic")
        else:
            ax.text(b.x + b.w / 2, b.y + b.d / 2, label, ha="center", va="center", fontsize=7, wrap=True)

    pad = 6
    ax.set_xlim(-pad, room.width_in + pad)
    ax.set_ylim(-pad, room.length_in + pad)
    ax.set_aspect("equal")
    ax.set_xlabel("inches (west → east)")
    ax.set_ylabel("inches (south → north)")
    ax.set_title(title)
    ax.grid(True, alpha=0.2)
    fig.tight_layout()
    return fig
