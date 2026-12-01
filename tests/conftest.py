"""Tests run against a small fixed catalog so they don't depend on the real IKEA import."""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ.setdefault("CATALOG_PATH", str(HERE / "fixtures" / "sample_catalog.csv"))
os.environ.setdefault("INDEX_PATH", str(HERE / "fixtures" / "no_index.json"))
