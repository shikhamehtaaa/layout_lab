"""FastAPI web app. Run locally with:
    uvicorn app:app --reload
On Cloud Run (buildpack entrypoint):
    uvicorn app:app --host 0.0.0.0 --port $PORT

Routes
  GET  /                 the page (static/index.html)
  POST /api/floorplan    room -> empty floor plan image (preview)
  POST /api/design       DesignRequest -> plan, floor plan image, items, warnings
  GET  /healthz          health check
"""
from __future__ import annotations

import base64
import io
import logging
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

import matplotlib.pyplot as plt  # noqa: E402
from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from core.models import DesignRequest, Room  # noqa: E402
from core.render import render_floor_plan  # noqa: E402
from pipeline import design_room  # noqa: E402

log = logging.getLogger("fits")
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Fits: room layout agent")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.post("/api/floorplan")
def floorplan(room: Room):
    return {"image": _png(render_floor_plan(room, [], title="Your empty room"))}


@app.post("/api/design")
async def design(req: DesignRequest):
    try:
        result = await design_room(req)
    except Exception as e:  # noqa: BLE001 - show the error in the UI instead of a blank 500
        log.exception("design failed")
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}") from e

    body = {
        "ok": result.ok,
        "rounds": result.rounds,
        "timed_out": result.timed_out,
        "input_errors": result.input_errors,
        "blocked_reason": result.blocked_reason,
        "rejections": result.rejections,
        "plan": result.plan.model_dump() if result.plan else None,
    }
    enf = result.enforcement
    if enf is not None:
        body.update({
            "errors": enf.errors,
            "warnings": enf.warnings,
            "total_new_cost": enf.total_new_cost,
            "items": [{
                "id": i.item_id, "name": i.label, "category": i.category,
                "size": f"{i.w:g} × {i.d:g} × {i.h:g} in",
                "price": None if i.owned else i.price,
                "price_estimated": i.price_estimated,
                "owned": i.owned, "url": i.url,
            } for i in enf.line_items],
            "image": _png(render_floor_plan(req.room, enf.boxes, title="Proposed layout")),
        })
    return body
