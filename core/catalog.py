"""Product catalog + hybrid search.

Hybrid = hard filters (category, size, price) THEN a blend of
  * keyword score (BM25-style term matching on name, tags, description)
  * semantic score (cosine similarity of Gemini embeddings)
If the embedding index is missing or the embedding call fails, search falls
back to keyword-only and says so in the result.
Build the index with:  python scripts/build_index.py
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd

from .models import Product

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CATALOG_PATH = Path(os.getenv("CATALOG_PATH", DATA_DIR / "catalog.csv"))
INDEX_PATH = Path(os.getenv("INDEX_PATH", DATA_DIR / "catalog_embeddings.json"))
SEMANTIC_WEIGHT = float(os.getenv("SEMANTIC_WEIGHT", "0.6"))

_TOKEN = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def product_text(p: Product) -> str:
    return f"{p.name}. {p.category}. {p.style_tags.replace(';', ', ')}. {p.description}"


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class Catalog:
    def __init__(self, csv_path: Path = CATALOG_PATH, index_path: Path = INDEX_PATH):
        df = pd.read_csv(csv_path, dtype={"id": str, "url": str, "source": str, "price_source": str}).fillna(
            {"url": "", "style_tags": "", "description": "", "source": "", "price_source": ""})
        self.products: list[Product] = []
        for row in df.to_dict(orient="records"):
            for col in ("diagonal_in", "price"):
                v = row.get(col)
                row[col] = None if v is None or pd.isna(v) or v == "" else float(v)
            est = row.get("dims_estimated", False)
            row["dims_estimated"] = str(est).strip().lower() == "true"
            self.products.append(Product(**row))
        self._by_id = {p.id: p for p in self.products}

        self.vectors: dict[str, list[float]] = {}
        if index_path.exists():
            self.vectors = json.loads(index_path.read_text())

        # Pre-compute keyword statistics.
        self._doc_tokens = {p.id: Counter(_tokens(product_text(p))) for p in self.products}
        self._avg_len = sum(sum(c.values()) for c in self._doc_tokens.values()) / max(len(self.products), 1)
        df_counts: Counter = Counter()
        for c in self._doc_tokens.values():
            df_counts.update(c.keys())
        n = len(self.products)
        self._idf = {t: math.log(1 + (n - k + 0.5) / (k + 0.5)) for t, k in df_counts.items()}

    def get(self, product_id: str) -> Optional[Product]:
        return self._by_id.get(product_id)

    def categories(self) -> list[str]:
        return sorted({p.category for p in self.products})

    # ---- scoring --------------------------------------------------------
    def _bm25(self, query: str, pid: str, k1: float = 1.2, b: float = 0.75) -> float:
        doc = self._doc_tokens[pid]
        length = sum(doc.values())
        score = 0.0
        for t in set(_tokens(query)):
            f = doc.get(t, 0)
            if f:
                score += self._idf.get(t, 0) * f * (k1 + 1) / (f + k1 * (1 - b + b * length / self._avg_len))
        return score

    def search(self, query: str, category: str = "", max_width_in: float = 0,
               max_depth_in: float = 0, max_price: float = 0, top_k: int = 5,
               embed_fn=None) -> dict:
        cat = category.strip().lower().replace(" ", "_")
        candidates = [
            p for p in self.products
            if (not cat or p.category == cat)
            and (not max_width_in or p.width_in <= max_width_in)
            and (not max_depth_in or p.depth_in <= max_depth_in)
            and (not max_price or p.price is None or p.price <= max_price)
        ]
        if not candidates:
            return {"mode": "none", "results": [],
                    "message": "Nothing matches these filters. Loosen a size or price limit, "
                               "or tell the user this category doesn't fit."}

        kw = {p.id: self._bm25(query, p.id) for p in candidates}
        top_kw = max(kw.values()) or 1.0
        kw = {k: v / top_kw for k, v in kw.items()}

        sem, mode = {}, "keyword-only"
        if self.vectors and embed_fn is not None and query.strip():
            try:
                qv = embed_fn([query], "RETRIEVAL_QUERY")[0]
                sem = {p.id: _cosine(qv, self.vectors[p.id]) for p in candidates if p.id in self.vectors}
                mode = "hybrid"
            except Exception as e:  # noqa: BLE001 - fall back rather than crash the agent
                mode = f"keyword-only (embedding failed: {type(e).__name__})"

        w = SEMANTIC_WEIGHT if sem else 0.0
        scored = sorted(candidates, key=lambda p: w * sem.get(p.id, 0) + (1 - w) * kw[p.id],
                        reverse=True)[:max(1, top_k)]
        return {
            "mode": mode,
            "results": [
                {"id": p.id, "name": p.name, "category": p.category,
                 "width_in": p.width_in, "depth_in": p.depth_in, "height_in": p.height_in,
                 "price": p.price if p.price is not None else "unknown (see store link)",
                 **({"price_is_estimate": True} if p.price_source == "synthetic" else {}),
                 "style_tags": p.style_tags, "description": p.description,
                 **({"dimensions_partly_estimated": True} if p.dims_estimated else {}),
                 **({"diagonal_in": p.diagonal_in} if p.diagonal_in else {}),
                 "score": round(w * sem.get(p.id, 0) + (1 - w) * kw[p.id], 3)}
                for p in scored
            ],
        }


@lru_cache(maxsize=1)
def get_catalog() -> Catalog:
    return Catalog()
