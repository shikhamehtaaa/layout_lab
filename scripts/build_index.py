"""Embeds every catalog product and writes data/catalog_embeddings.json.
Run after editing data/catalog.csv:   python scripts/build_index.py
Commit the JSON so Cloud Run doesn't re-embed on every cold start."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from core.catalog import INDEX_PATH, Catalog, product_text  # noqa: E402
from core.embeddings import embed  # noqa: E402

catalog = Catalog(index_path=Path("/nonexistent"))
texts = [product_text(p) for p in catalog.products]
print(f"Embedding {len(texts)} products…")
vectors = embed(texts, "RETRIEVAL_DOCUMENT")
index = {p.id: [round(x, 5) for x in v] for p, v in zip(catalog.products, vectors)}
INDEX_PATH.write_text(json.dumps(index))
print(f"Wrote {INDEX_PATH}")