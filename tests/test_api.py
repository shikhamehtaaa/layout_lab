"""API tests with the agent pipeline mocked out (no model calls)."""
from fastapi.testclient import TestClient

import app as app_module
from core.guardrails import EnforceResult
from core.models import DesignPlan, PlannedItem
from pipeline import DesignResult

client = TestClient(app_module.app)

ROOM = {"width_in": 120, "length_in": 120, "ceiling_in": 144,
        "openings": [{"kind": "door", "wall": "south", "offset_in": 6, "width_in": 32}]}


def test_index_and_health():
    assert client.get("/").status_code == 200
    assert client.get("/healthz").json() == {"ok": True}


def test_floorplan_preview_returns_png():
    r = client.post("/api/floorplan", json=ROOM)
    assert r.status_code == 200 and r.json()["image"].startswith("data:image/png;base64,")


def test_design_endpoint_shape(monkeypatch):
    plan = DesignPlan(summary="ok", notes="", accessories=[],
                      placements=[PlannedItem(item_id="SOFA-001", x_in=40, y_in=88, rotation=0, reason="")])

    async def fake_design_room(req):
        return DesignResult(ok=True, plan=plan, rounds=1,
                            enforcement=EnforceResult(ok=True, total_new_cost=449))

    monkeypatch.setattr(app_module, "design_room", fake_design_room)
    r = client.post("/api/design", json={"room": ROOM, "wants": ["sofa"]})
    body = r.json()
    assert r.status_code == 200 and body["ok"] and body["plan"]["summary"] == "ok"
    assert body["image"].startswith("data:image/png")


def test_design_errors_are_reported(monkeypatch):
    async def boom(req):
        raise RuntimeError("model not found")

    monkeypatch.setattr(app_module, "design_room", boom)
    r = client.post("/api/design", json={"room": ROOM})
    assert r.status_code == 500 and "model not found" in r.json()["detail"]
