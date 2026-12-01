import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "prices", Path(__file__).resolve().parent.parent / "scripts" / "add_synthetic_prices.py")
prices = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prices)


def row(**kw):
    base = {"id": "X-1", "name": "Test sofa", "category": "sofa", "width_in": "72",
            "depth_in": "34", "height_in": "32", "description": "", "style_tags": "", "diagonal_in": ""}
    base.update(kw)
    return base


def test_deterministic_and_retail_rounded():
    a, b = prices.estimate_price(row()), prices.estimate_price(row())
    assert a == b and str(int(a)).endswith("9")


def test_bigger_and_leather_cost_more():
    small = prices.estimate_price(row(width_in="60"))
    big = prices.estimate_price(row(width_in="96"))
    leather = prices.estimate_price(row(width_in="60", style_tags="leather"))
    assert big > small and leather > small


def test_clamped_to_range():
    p = prices.estimate_price(row(category="side_table", width_in="500"))
    assert p <= 299


def test_unknown_category_returns_none():
    assert prices.estimate_price(row(category="spaceship")) is None
