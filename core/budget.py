"""Size budget: interior-design rules of thumb turned into max dimensions per
category. The agent uses these as hard filters when searching the catalog.
Tune the numbers freely; they are starting points, not gospel.
"""
from __future__ import annotations

from .models import OwnedItem, Room
from .standards import clearance, front_clearance, standard_sizes

COMMON_RUGS = [(48, 72, "4x6"), (60, 84, "5x7"), (60, 96, "5x8"), (72, 108, "6x9"),
               (96, 120, "8x10"), (108, 144, "9x12")]


def size_budget(room: Room, owned: list[OwnedItem] | None = None) -> dict:
    long_wall = max(room.width_in, room.length_in)
    short_wall = min(room.width_in, room.length_in)

    sofa_w = min(long_wall - 30, 96)
    stand_w = min(long_wall - 24, 80)

    # Sofa on one wall, TV on the facing wall: distance across the short side.
    view_dist = short_wall - 36 - 16
    tv_min, tv_max = max(32, round(view_dist / 1.5)), max(32, round(view_dist / 1.0))

    rugs = [label for w, d, label in COMMON_RUGS
            if (w <= room.width_in - 12 and d <= room.length_in - 12)
            or (d <= room.width_in - 12 and w <= room.length_in - 12)]

    tips = []
    if room.ceiling_in >= 120:
        tips.append("High ceiling: use vertical art, a tall floor lamp or tall shelving to fill the height.")
    elif room.ceiling_in < 96:
        tips.append("Low ceiling: keep furniture low and avoid tall, heavy pieces.")
    if long_wall * short_wall < 150 * 144:
        tips.append("Small room: favour loveseats, round or nesting tables and leggy furniture.")

    return {
        "room_inches": {"width": room.width_in, "length": room.length_in, "ceiling": room.ceiling_in},
        "max_sizes_inches": {
            "sofa": {"max_width": sofa_w, "max_depth": 40},
            "armchair": {"max_width": 36, "max_depth": 36},
            "coffee_table": {"max_width": round(sofa_w * 2 / 3), "max_depth": 26,
                             "rule": "about 2/3 of the sofa's length"},
            "side_table": {"max_width": 22, "max_depth": 22},
            "tv_stand": {"max_width": stand_w, "max_depth": 20},
            "rug": {"max_width": room.width_in - 12, "max_depth": room.length_in - 12,
                    "standard_sizes_that_fit": rugs},
            "floor_lamp": {"max_width": 20, "max_depth": 20},
            "ottoman": {"max_width": 36, "max_depth": 36},
            "bookshelf": {"max_width": min(long_wall - 24, 72), "max_depth": 16,
                          "needs_in_front": front_clearance("bookshelf")},
        },
        "standard_sizes_that_fit_poche": {
            cat: [s["name"] for s in standard_sizes(cat)
                  if s["width_in"] <= lim["max_width"] and s["depth_in"] <= lim["max_depth"]]
            for cat, lim in (("sofa", {"max_width": sofa_w, "max_depth": 40}),
                             ("coffee_table", {"max_width": round(sofa_w * 2 / 3), "max_depth": 30}),
                             ("tv_stand", {"max_width": stand_w, "max_depth": 20}))
        },
        "clearances_inches_poche": {c: clearance(c) for c in
                                    ("sofa", "armchair", "coffee_table", "side_table", "ottoman",
                                     "tv_stand", "bookshelf", "floor_lamp")},
        "tv_diagonal_inches": {"min": tv_min, "max": tv_max,
                               "viewing_distance_estimate": view_dist},
        "owned_items": [o.model_dump() for o in (owned or [])],
        "tips": tips,
    }
