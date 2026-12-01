"""Adds SYNTHETIC (estimated) prices to data/catalog.csv.

The IKEA dataset has no prices, so this fills them with a simple, explainable
model so the budget feature works:

    price = (base + rate * size) * material multiplier * small random jitter

  * size is width, footprint area, or width x height depending on the category
  * materials like leather, walnut or marble cost more; sofa-beds and storage add a bit
  * jitter is +/-12%, seeded by the product id, so prices are stable between runs
  * rounded to retail-style prices ending in 9, and clamped to a sane range

Only BLANK prices are filled. If you type a real price into catalog.csv, set its
price_source to "manual" and this script leaves it alone.
Every synthetic price is marked price_source="synthetic" and shown as an estimate in the UI.

Usage:  python scripts/add_synthetic_prices.py [path/to/catalog.csv]
"""
from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

DEFAULT_CSV = Path(__file__).resolve().parent.parent / "data" / "catalog.csv"

# category: (base $, rate $, size measure, min $, max $)
MODEL = {
    "sofa":         (100, 8.0,   "width",       199, 2999),
    "armchair":     (80,  5.0,   "width",        79,  999),
    "coffee_table": (30,  2.5,   "width",        39,  599),
    "side_table":   (20,  3.0,   "width",        19,  299),
    "ottoman":      (30,  4.0,   "width",        29,  399),
    "rug":          (0,   0.012, "area",         19,  999),
    "tv_stand":     (40,  4.0,   "width",        59,  899),
    "bookshelf":    (30,  0.10,  "width_height", 39,  899),
    "floor_lamp":   (25,  0.6,   "height",       19,  299),
    "table_lamp":   (15,  1.5,   "height",        9,  199),
    "wall_art":     (10,  0.04,  "width_height",  5,  299),
    "tv":           (-300, 12.0, "diagonal",    199, 1999),
}

MATERIAL_MULTIPLIER = [
    ("leather", 1.6), ("velvet", 1.15), ("boucle", 1.15), ("rattan", 1.2), ("cane", 1.2),
    ("walnut", 1.25), ("oak", 1.2), ("solid", 1.15), ("marble", 1.25), ("stone", 1.2),
    ("glass", 1.1), ("high-gloss", 1.1), ("wool", 1.3), ("handmade", 2.0),
    ("sofa-bed", 1.2), ("sleeper", 1.2), ("with storage", 1.15), ("u-shaped", 1.1),
]
JITTER = 0.12


def _jitter(product_id: str) -> float:
    """Deterministic number in [1 - JITTER, 1 + JITTER] from the product id."""
    h = int(hashlib.sha256(product_id.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return 1 - JITTER + 2 * JITTER * h


def _retail_round(x: float) -> float:
    """349.0, 89.0, 1299.0 ... (prices ending in 9)."""
    if x < 20:
        return max(round(x) - 0.01, 4.99)
    step = 10 if x < 1000 else 50
    return float(max(int(round(x / step)) * step - 1, 9))


def estimate_price(row: dict) -> float | None:
    cat = row["category"]
    if cat not in MODEL:
        return None
    base, rate, measure, lo, hi = MODEL[cat]
    w, d, h = (float(row.get(k) or 0) for k in ("width_in", "depth_in", "height_in"))
    size = {
        "width": w, "area": w * d, "height": h, "width_height": w * h,
        "diagonal": float(row.get("diagonal_in") or 0),
    }[measure]
    price = base + rate * size

    text = f"{row.get('name', '')} {row.get('description', '')} {row.get('style_tags', '')}".lower()
    for word, mult in MATERIAL_MULTIPLIER:
        if word in text:
            price *= mult

    price *= _jitter(row["id"])
    return _retail_round(min(max(price, lo), hi))


def main(path: Path) -> None:
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    fields = list(rows[0].keys())
    if "price_source" not in fields:
        fields.append("price_source")

    filled = 0
    for r in rows:
        if r.get("price_source") == "manual" or (r.get("price") not in (None, "")):
            r.setdefault("price_source", r.get("price_source") or "manual")
            continue
        p = estimate_price(r)
        if p is not None:
            r["price"], r["price_source"] = p, "synthetic"
            filled += 1

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    from collections import defaultdict
    by_cat = defaultdict(list)
    for r in rows:
        if r.get("price"):
            by_cat[r["category"]].append(float(r["price"]))
    print(f"Filled {filled} synthetic prices in {path}")
    for cat, ps in sorted(by_cat.items()):
        ps.sort()
        print(f"  {cat:13s} n={len(ps):4d}  min ${ps[0]:,.0f}  median ${ps[len(ps)//2]:,.0f}  max ${ps[-1]:,.0f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV)
