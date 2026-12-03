"""Hand-drawn font + furniture labels that fit inside their pieces (for core/render.py).

    from core.sketch_text import hand_font, label_box
    ax.set_title("Proposed layout", fontproperties=hand_font(16))
    label_box(ax, x, y, w, d, "Söderhamn Compact 3-seat sofa")

label_box():
  * rotates the label for tall/narrow pieces (e.g. a sofa against the east wall)
  * wraps onto up to 3 lines and shrinks the font until it fits inside the piece
  * draws a soft paper-coloured backing so it stays readable over seat lines
  * only truncates with "…" if it still can't fit at the smallest size

Call label_box AFTER the axis limits and aspect are set (it measures the text at final scale).
"""
from __future__ import annotations

import textwrap
from functools import lru_cache
from pathlib import Path

from matplotlib import font_manager
from matplotlib.font_manager import FontProperties

FONT_DIR = Path(__file__).resolve().parent.parent / "static" / "fonts"
# First font found is used. Fonts are SIL Open Font License (Google Fonts).
PREFERRED = ["PatrickHand-Regular.ttf""ShadowsIntoLightTwo-Regular.ttf"]
PAPER = "#fffdf8"
INK = "#3a4641"


@lru_cache(maxsize=1)
def _font_path() -> str | None:
    for name in PREFERRED:
        path = FONT_DIR / name
        if path.exists():
            font_manager.fontManager.addfont(str(path))
            return str(path)
    return None  # falls back to matplotlib's default font


def hand_font(size: float = 10) -> FontProperties:
    path = _font_path()
    return FontProperties(fname=path, size=size) if path else FontProperties(size=size)


def _extent(ax, text: str, size: float, rotation: float) -> tuple[float, float]:
    """Width and height of the text in data units (inches on the plan)."""
    t = ax.text(0, 0, text, fontproperties=hand_font(size), rotation=rotation,
                ha="center", va="center", linespacing=1.0)
    bb = t.get_window_extent(renderer=ax.figure.canvas.get_renderer())
    t.remove()
    (x0, y0), (x1, y1) = ax.transData.inverted().transform([[bb.x0, bb.y0], [bb.x1, bb.y1]])
    return abs(x1 - x0), abs(y1 - y0)


def label_box(ax, x: float, y: float, w: float, d: float, text: str,
              max_size: float = 11, min_size: float = 6, color: str = INK, backing: bool = True):
    """Place `text` centred inside the box (x, y, w, d) in data coordinates.
    Call this AFTER set_xlim/set_ylim/set_aspect, because it measures text at the final scale."""
    ax.apply_aspect()
    rotation = 90 if d > w * 1.25 else 0
    avail_w, avail_h = w * 0.86, d * 0.8

    size = max_size
    best = None
    while size >= min_size:
        for width_chars in (40, 28, 20, 15, 11, 8):
            lines = textwrap.wrap(text, width_chars)
            if len(lines) > 3:
                continue
            candidate = "\n".join(lines)
            tw, th = _extent(ax, candidate, size, rotation)
            if tw <= avail_w and th <= avail_h:
                best = (candidate, size)
                break
        if best:
            break
        size -= 0.5

    if best is None:  # still too big: smallest size, shortened
        size = min_size
        candidate = text
        while len(candidate) > 4:
            candidate = candidate[:-2].rstrip(" ,")
            tw, th = _extent(ax, candidate + "…", size, rotation)
            if tw <= avail_w and th <= avail_h:
                break
        best = (candidate + "…", size)

    kwargs = dict(fontproperties=hand_font(best[1]), rotation=rotation, ha="center", va="center",
                  color=color, linespacing=1.0, zorder=10)
    if backing:
        kwargs["bbox"] = dict(boxstyle="round,pad=0.18", fc=PAPER, ec="none", alpha=0.85)
    return ax.text(x + w / 2, y + d / 2, best[0], **kwargs)
