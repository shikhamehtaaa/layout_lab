"""Converts the Hugging Face IKEA dataset (T-K-233/ikea-furniture) into data/catalog.csv.

Download ONLY these files from the dataset (skip the 10 GB of 3D models/photos):
    data/manifest.json
    data/catalog-0.json ... data/catalog-7.json
Put them in one folder, then run:
    python scripts/import_ikea.py path/to/folder
    python scripts/build_index.py

What it does
  * keeps living-room categories and maps them to our categories
  * converts metres -> inches and normalises the inconsistent dimension keys
  * drops modules, covers and parts that aren't standalone furniture
  * de-duplicates products listed in several countries (prefers the US listing)
  * builds a factual description + style tags from the name, type, variant and colours
  * adds generic TVs from Poché standard sizes (IKEA doesn't sell TVs)

The dataset has NO prices, so `price` is left blank here; run
scripts/add_synthetic_prices.py afterwards to fill clearly-labeled estimates.
Source: https://huggingface.co/datasets/T-K-233/ikea-furniture (product data © IKEA).
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "catalog.csv"
POCHE = ROOT / "data" / "poche_dimensions.csv"
M_TO_IN = 39.3701

# IKEA category name -> our category
CATEGORY_MAP = {
    "Three-seat sofas": "sofa", "Loveseats": "sofa", "Sofas & sectionals": "sofa",
    "Modular sofas": "sofa", "Sofas with chaise lounge": "sofa", "Sectionals": "sofa",
    "Sleeper sofas & sofa beds": "sofa", "Sleeper sofa beds": "sofa", "Loveseat sleepers": "sofa",
    "Armchairs & accent chairs": "armchair", "Fabric armchairs": "armchair",
    "Leather armchairs": "armchair", "Rattan chairs": "armchair", "Lounge chairs": "armchair",
    "Reclining chairs": "armchair",
    "Coffee tables": "coffee_table", "Nesting tables": "coffee_table",
    "End tables & side tables": "side_table",
    "Rugs": "rug", "Medium, large and extra-large rugs": "rug", "Round rugs": "rug",
    "Handmade rugs": "rug", "Runners & small rugs": "rug",
    "TV stands & benches": "tv_stand", "BESTÅ TV benches": "tv_stand",
    "Floor lamps": "floor_lamp", "Table lamps": "table_lamp",
    "Wall art": "wall_art", "Art prints & posters": "wall_art", "Poster & picture frames": "wall_art",
    "Gallery wall & collage picture frames": "wall_art",
    "Bookshelves & bookcases": "bookshelf",
    "Ottomans, footstools & poufs": "ottoman", "Upholstered ottomans": "ottoman",
    "Rattan ottomans": "ottoman", "Leather ottomans": "ottoman",
}

# Product types that are parts, not standalone furniture.
EXCLUDE_TYPE = re.compile(r"\b(module|section|cover|leg|legs|cushion|shade|insert|"
                          r"underframe|frame for|top panel|armrest|backrest|headrest)\b", re.I)

# Used when IKEA lists no height (flagged in dims_estimated).
DEFAULT_HEIGHT = {"sofa": 32, "armchair": 30, "coffee_table": 18, "side_table": 22, "rug": 0.5,
                  "tv_stand": 20, "floor_lamp": 60, "table_lamp": 18, "wall_art": 1,
                  "bookshelf": 72, "ottoman": 17}

# Footprint for lamps listed with height only (Poché: floor lamp 14").
DEFAULT_FOOTPRINT = {"floor_lamp": 14, "table_lamp": 10}

# Plausible width range in inches; outside this is probably bad data.
WIDTH_RANGE = {"sofa": (40, 160), "armchair": (18, 50), "coffee_table": (14, 80),
               "side_table": (8, 36), "rug": (20, 200), "tv_stand": (20, 120),
               "floor_lamp": (6, 40), "table_lamp": (3, 30), "wall_art": (4, 120),
               "bookshelf": (10, 120), "ottoman": (12, 60)}

MATERIALS = ["oak", "birch", "walnut", "pine", "beech", "ash", "acacia", "bamboo", "rattan",
             "cane", "leather", "velvet", "linen", "cotton", "wool", "jute", "seagrass", "metal",
             "steel", "glass", "marble", "stone", "ceramic", "brass", "paper", "boucle",
             "high-gloss", "veneer", "terracotta"]


def to_inches(m) -> float | None:
    try:
        return round(float(m) * M_TO_IN, 1)
    except (TypeError, ValueError):
        return None


def footprint(dims: dict) -> tuple[float | None, float | None, float | None, bool]:
    """Return (width, depth, height, estimated?) in inches from IKEA's mixed keys."""
    d = {k.lower(): v for k, v in (dims or {}).items()}
    h = to_inches(d.get("height") or d.get("max. height"))
    if "diameter" in d:
        dia = to_inches(d["diameter"])
        return dia, dia, h, False
    w, dep, length = to_inches(d.get("width")), to_inches(d.get("depth")), to_inches(d.get("length"))
    if w and dep:
        return w, dep, h, False
    if length and w:  # rugs and tables: length x width
        return max(length, w), min(length, w), h, False
    if length and dep:
        return length, dep, h, False
    return w or length, dep, h, True


def country(url: str) -> str:
    m = re.search(r"ikea\.com/(\w+)/", url or "")
    return m.group(1) if m else ""


def load_rows(folder: Path):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    cols = manifest["columns"]
    cat_names = {tuple(c["path"]): c["name"] for c in manifest["categories"]}
    color_names = {c["id"]: c["name"].lower() for c in manifest["colors"]}
    for chunk in manifest["chunks"]:
        p = folder / chunk
        if not p.exists():
            print(f"  (missing {chunk}, skipping)")
            continue
        for raw in json.loads(p.read_text(encoding="utf-8")):
            yield dict(zip(cols, raw)), cat_names, color_names


def main(folder: Path) -> None:
    best: dict[tuple, dict] = {}
    seen = kept = 0
    for r, cat_names, color_names in load_rows(folder):
        seen += 1
        ikea_cat = cat_names.get(tuple(r["path"] or []))
        cat = CATEGORY_MAP.get(ikea_cat)
        if not cat or EXCLUDE_TYPE.search(r.get("type") or ""):
            continue
        w, d, h, est = footprint(r.get("dimensions"))
        if cat == "wall_art":
            d = d or 1.0
        if cat in DEFAULT_FOOTPRINT and (not w or not d):  # lamps usually only list a height
            w = d = DEFAULT_FOOTPRINT[cat]
            est = True
        if not w or not d:
            continue
        lo, hi = WIDTH_RANGE[cat]
        if not lo <= w <= hi:
            continue
        if not h:
            h, est = DEFAULT_HEIGHT[cat], True

        colors = [color_names.get(c, "") for c in (r.get("colors") or [])]
        variant = r.get("variant") or ""
        text = f"{r.get('type', '')} {variant}".lower()
        tags = [c for c in colors if c] + [m for m in MATERIALS if m in text]
        row = {
            "id": f"IKEA-{r['id']}",
            "name": f"{r['name'].title()} {r.get('type', '')}".strip() + (f", {variant}" if variant else ""),
            "category": cat,
            "width_in": round(w, 1), "depth_in": round(d, 1), "height_in": round(h, 1),
            "price": "",
            "style_tags": ";".join(dict.fromkeys(tags)),
            "description": (f"IKEA {r['name'].title()} {(r.get('type') or '').lower()}"
                            + (f" in {variant}" if variant else "")
                            + (f". Colours: {', '.join(c for c in colors if c)}" if any(colors) else "")
                            + f". Category: {ikea_cat}."),
            "url": r.get("productUrl") or "",
            "diagonal_in": "",
            "dims_estimated": est,
            "source": "IKEA (HF T-K-233/ikea-furniture)",
        }
        key = (r["name"], r.get("type"), variant, round(w), round(d))
        prev = best.get(key)
        if prev is None or (country(row["url"]) == "us" and country(prev["url"]) != "us"):
            best[key] = row
            kept += 1

    rows = sorted(best.values(), key=lambda x: (x["category"], x["name"]))

    # Generic TVs from Poché (CC BY 4.0) since IKEA doesn't sell TVs.
    if POCHE.exists():
        for p in csv.DictReader(POCHE.open(encoding="utf-8")):
            m = re.match(r"tv-(\d+)$", p["id"])
            if m:
                diag = int(m.group(1))
                rows.append({
                    "id": f"GEN-TV-{diag}", "name": f"Generic {diag}in TV", "category": "tv",
                    "width_in": float(p["width_in"]), "depth_in": float(p["depth_in"]),
                    "height_in": round(diag * 0.49, 1), "price": "", "style_tags": "tv",
                    "description": f"Standard {diag} inch flat-screen TV size", "url": "",
                    "diagonal_in": diag, "dims_estimated": True, "source": "Poché standard size (CC BY 4.0)",
                })

    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    from collections import Counter
    print(f"Read {seen} IKEA rows -> wrote {len(rows)} products to {OUT}")
    for cat, n in sorted(Counter(r["category"] for r in rows).items()):
        print(f"  {cat:13s} {n}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/import_ikea.py path/to/folder_with_manifest_and_chunks")
    main(Path(sys.argv[1]))
