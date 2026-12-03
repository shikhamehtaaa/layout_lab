"""Placement helper, tool limits and the time-budget fallback (no model calls)."""
import asyncio
import types as pytypes

from core.arrange import arrange
from core.catalog import get_catalog
from core.checker import check_layout, resolve_placements
from core.models import DesignRequest, Opening, Placement, Room


def room():
    return Room(width_in=120, length_in=120, ceiling_in=144,
                openings=[Opening(kind="door", wall="south", offset_in=6, width_in=32)])


def boxes_for(placements):
    return resolve_placements([Placement(**p) for p in placements], get_catalog(), [])[0]


def test_wall_front_of_and_centered_on_make_a_valid_layout():
    plan = [
        {"item_id": "SOFA-001", "anchor": "wall", "wall": "north"},
        {"item_id": "TABLE-001", "anchor": "front_of", "target": "SOFA-001", "gap_in": 16},
        {"item_id": "RUG-001", "anchor": "centered_on", "target": "TABLE-001"},
        {"item_id": "STAND-002", "anchor": "wall", "wall": "south"},
    ]
    placements, problems = arrange(room(), plan, get_catalog(), [])
    assert not problems
    sofa, table = placements[0], placements[1]
    assert sofa["y_in"] == 120 - 32                       # back against north wall
    assert table["y_in"] == 120 - 32 - 16 - 32            # 16" in front of the sofa
    assert check_layout(room(), boxes_for(placements)).ok


def test_auto_along_slides_away_from_the_door():
    # TV stand on the south wall must not sit in the door swing (x 6..38)
    placements, problems = arrange(room(), [{"item_id": "STAND-002", "anchor": "wall", "wall": "south"}],
                                   get_catalog(), [])
    assert not problems and placements[0]["x_in"] >= 38


def test_east_wall_rotates_item():
    placements, _ = arrange(room(), [{"item_id": "SOFA-001", "anchor": "wall", "wall": "east"}], get_catalog(), [])
    p = placements[0]
    assert p["rotation"] == 90 and p["x_in"] == 120 - 32


def test_too_long_for_wall_is_reported():
    small = Room(width_in=50, length_in=50, ceiling_in=96)
    _, problems = arrange(small, [{"item_id": "SOFA-001", "anchor": "wall", "wall": "north"}], get_catalog(), [])
    assert problems and "longer than" in problems[0]


class FakeCtx:
    def __init__(self, state):
        self.state = state


def test_layout_attempt_and_search_limits(monkeypatch):
    import room_agent.tools as tools
    monkeypatch.setattr(tools, "MAX_LAYOUT_ATTEMPTS", 2)
    monkeypatch.setattr(tools, "MAX_SEARCHES", 1)
    monkeypatch.setattr(tools, "embed", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    ctx = FakeCtx({"room": room().model_dump(), "owned": []})
    bad = [{"item_id": "SOFA-001", "anchor": "exact", "x_in": 100, "y_in": 0, "rotation": 0}]
    assert tools.try_arrangement(bad, ctx)["attempts_left"] == 1
    assert tools.try_arrangement(bad, ctx)["attempts_left"] == 0
    third = tools.try_arrangement(bad, ctx)
    assert third.get("stop") and third["best_placements"]
    assert tools.search_catalog("cozy", "sofa", 0, 0, 0, 5, ctx)["results"]
    assert tools.search_catalog("cozy", "rug", 0, 0, 0, 5, ctx)["results"] == []


def test_time_budget_returns_best_layout(monkeypatch):
    import pipeline

    async def slow_run(runner, user_id, session_id, text, result):
        sess = await runner.session_service.get_session(app_name=pipeline.APP_NAME, user_id=user_id,
                                                        session_id=session_id)
        # pretend the agent already tried a valid layout, then hangs
        from google.adk.events import Event, EventActions
        await runner.session_service.append_event(sess, Event(author="designer", actions=EventActions(
            state_delta={"best_layout": {"placements": [{"item_id": "SOFA-001", "x_in": 40, "y_in": 88,
                                                         "rotation": 0}], "n_errors": 0}})))
        await asyncio.sleep(60)

    monkeypatch.setattr(pipeline, "_run_once", slow_run)
    monkeypatch.setattr(pipeline, "TIME_BUDGET_S", 16)
    req = DesignRequest(room=room(), wants=["sofa"])
    res = asyncio.run(pipeline.design_room(req))
    assert res.timed_out and res.ok and res.plan.placements[0].item_id == "SOFA-001"
