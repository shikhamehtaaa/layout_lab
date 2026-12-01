"""Poché furniture standards (CC BY 4.0, https://getpoche.com/data/).

Gives us two things the checker and size budget use:
  * clearance(category): recommended free space around a piece, in inches
  * standard_sizes(category): common real-world sizes, for "what size fits here?"
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path
from statistics import median

POCHE_PATH = Path(__file__).resolve().parent.parent / "data" / "poche_dimensions.csv"

# Poché id prefix -> our category (checked in order, so tv-stand before tv).
PREFIX_MAP = [
    ("tv-stand", "tv_stand"), ("tv-", "tv"),
    ("sofa-table", "console"), ("sofa-", "sofa"), ("loveseat", "sofa"), ("sectional", "sofa"), ("sleeper", "sofa"),
    ("settee", "sofa"),
    ("armchair", "armchair"), ("accent-chair", "armchair"), ("recliner-up", "armchair"),
    ("ottoman", "ottoman"), ("pouf", "ottoman"),
    ("coffee-", "coffee_table"), ("side-", "side_table"), ("c-table", "side_table"),
    ("bookcase", "bookshelf"), ("floor-lamp", "floor_lamp"),
    ("rug-", "rug"), ("runner", "rug"),
    ("desk", "desk"), ("bed-", "bed"), ("dresser", "dresser"), ("nightstand", "nightstand"),
]

FALLBACK_CLEARANCE = 12.0


def _category(poche_id: str) -> str | None:
    for prefix, cat in PREFIX_MAP:
        if poche_id.startswith(prefix):
            return cat
    return None


@lru_cache(maxsize=1)
def _load() -> dict[str, list[dict]]:
    by_cat: dict[str, list[dict]] = {}
    if not POCHE_PATH.exists():
        return by_cat
    for row in csv.DictReader(POCHE_PATH.open(encoding="utf-8")):
        cat = _category(row["id"])
        if cat:
            by_cat.setdefault(cat, []).append(row)
    return by_cat


def clearance(category: str) -> float:
    """Median non-zero clearance for the category (0 for rugs and TVs)."""
    rows = _load().get(category, [])
    vals = [float(r["clearance_in"]) for r in rows if r["clearance_in"] not in ("", "0")]
    if category in ("rug", "tv"):
        return 0.0
    return float(median(vals)) if vals else FALLBACK_CLEARANCE


def front_clearance(category: str) -> float:
    """Space needed in front to open doors/drawers (bookcases, dressers, desks)."""
    vals = [float(r["clear_front_in"]) for r in _load().get(category, []) if r["clear_front_in"]]
    return max(vals) if vals else 0.0


def standard_sizes(category: str) -> list[dict]:
    return [{"name": r["name"], "width_in": float(r["width_in"]), "depth_in": float(r["depth_in"])}
            for r in _load().get(category, [])]
