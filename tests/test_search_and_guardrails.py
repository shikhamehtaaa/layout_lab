from core.budget import size_budget
from core.catalog import get_catalog
from core.guardrails import check_room_input, enforce_plan
from core.models import Accessory, DesignPlan, DesignRequest, Opening, OwnedItem, PlannedItem, Room


def room():
    return Room(width_in=120, length_in=120, ceiling_in=144,
                openings=[Opening(kind="door", wall="south", offset_in=6, width_in=32)])


def test_search_respects_size_filters():
    res = get_catalog().search("cozy", "sofa", max_width_in=70, max_depth_in=0, max_price=0, top_k=10)
    assert res["results"] and all(r["width_in"] <= 70 for r in res["results"])


def test_search_style_ranking_keyword_mode():
    res = get_catalog().search("rattan boho", "sofa", 0, 0, 0, 3)
    assert res["results"][0]["id"] == "SOFA-004"


def test_size_budget_small_room():
    b = size_budget(room())
    assert b["max_sizes_inches"]["sofa"]["max_width"] == 90
    assert "5x7" in b["max_sizes_inches"]["rug"]["standard_sizes_that_fit"]


def test_bad_room_input():
    req = DesignRequest(room=Room(width_in=12, length_in=120, ceiling_in=96))
    assert check_room_input(req)


def test_enforce_rejects_unknown_ids_and_missing_owned():
    req = DesignRequest(room=room(), owned=[OwnedItem(name="Bookshelf", category="bookshelf",
                                                      width_in=30, depth_in=12, height_in=72)])
    plan = DesignPlan(summary="", notes="", accessories=[],
                      placements=[PlannedItem(item_id="SOFA-999", x_in=0, y_in=0, rotation=0, reason="")])
    res = enforce_plan(plan, req, get_catalog())
    assert not res.ok
    assert any("Unknown" in e for e in res.errors)
    assert any("Bookshelf" in e for e in res.errors)


def test_enforce_accepts_valid_plan_and_budget():
    req = DesignRequest(room=room(), wants=["sofa", "tv"], budget=2000)
    plan = DesignPlan(
        summary="", notes="",
        placements=[PlannedItem(item_id="SOFA-001", x_in=40, y_in=88, rotation=0, reason="")],
        accessories=[Accessory(item_id="TV-050", reason="")],
    )
    res = enforce_plan(plan, req, get_catalog())
    assert res.ok, res.errors
    assert res.total_new_cost == 449 + 329
