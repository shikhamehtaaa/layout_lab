"""Basic Streamlit UI. Run locally with:  streamlit run app.py"""
from __future__ import annotations

import asyncio

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from core.models import DesignRequest, Opening, OwnedItem, Room  # noqa: E402
from core.render import render_floor_plan  # noqa: E402
from pipeline import design_room  # noqa: E402

CATEGORIES = ["sofa", "armchair", "coffee_table", "side_table", "ottoman", "rug", "tv_stand",
              "tv", "bookshelf", "floor_lamp", "table_lamp", "wall_art"]
WALLS = ["south", "north", "west", "east"]

st.set_page_config(page_title="Fits: room layout agent", layout="wide")
st.title("Fits")
st.caption("Tell us about your room. We'll plan a layout that actually fits.")

# ---------------------------------------------------------------- sidebar --
with st.sidebar:
    st.header("Room")
    width_ft = st.number_input("Width (ft, west → east)", 4.0, 50.0, 10.0, 0.5)
    length_ft = st.number_input("Length (ft, south → north)", 4.0, 50.0, 10.0, 0.5)
    ceiling_ft = st.number_input("Ceiling height (ft)", 7.0, 20.0, 12.0, 0.5)

    st.subheader("Door")
    door_wall = st.selectbox("Door wall", WALLS, index=0)
    door_offset = st.number_input("Door distance from corner (in)", 0.0, 600.0, 6.0, 1.0)
    door_width = st.number_input("Door width (in)", 24.0, 72.0, 32.0, 1.0)

    st.subheader("Window")
    has_window = st.checkbox("Room has a window", value=True)
    win_wall = st.selectbox("Window wall", WALLS, index=1, disabled=not has_window)
    win_offset = st.number_input("Window distance from corner (in)", 0.0, 600.0, 36.0, 1.0,
                                 disabled=not has_window)
    win_width = st.number_input("Window width (in)", 12.0, 240.0, 48.0, 1.0, disabled=not has_window)
    win_sill = st.number_input("Window sill height (in)", 0.0, 96.0, 30.0, 1.0, disabled=not has_window)

openings = [Opening(kind="door", wall=door_wall, offset_in=door_offset, width_in=door_width)]
if has_window:
    openings.append(Opening(kind="window", wall=win_wall, offset_in=win_offset,
                            width_in=win_width, sill_height_in=win_sill))
room = Room(width_in=width_ft * 12, length_in=length_ft * 12, ceiling_in=ceiling_ft * 12,
            openings=openings)

# ------------------------------------------------------------------- main --
left, right = st.columns([1, 1])
with left:
    wants = st.multiselect("What do you want for this room?", CATEGORIES,
                           default=["sofa", "rug", "tv_stand", "tv", "coffee_table"])
    style = st.text_input("Style", placeholder="e.g. warm mid-century, cozy, lots of wood")
    budget = st.number_input("Budget for new items ($, 0 = no limit)", 0.0, 50000.0, 2000.0, 50.0)
    st.markdown("**Furniture you already own** (inches)")
    owned_df = st.data_editor(
        pd.DataFrame(columns=["name", "category", "width_in", "depth_in", "height_in"]),
        num_rows="dynamic", width="stretch",
        column_config={"category": st.column_config.SelectboxColumn(options=CATEGORIES + ["desk", "bed", "other"])},
    )
    notes = st.text_area("Anything else?", placeholder="e.g. couch should face the window")
    go = st.button("Design my room", type="primary")

with right:
    st.pyplot(render_floor_plan(room, [], title="Your empty room"))

owned = []
for row in owned_df.dropna(how="all").to_dict(orient="records"):
    try:
        owned.append(OwnedItem(**row))
    except Exception:  # noqa: BLE001
        st.warning(f"Skipping owned item with missing values: {row}")

if go:
    req = DesignRequest(room=room, owned=owned, wants=wants, style=style,
                        budget=budget, notes=notes)
    with st.spinner("Measuring, searching and test-fitting furniture…"):
        result = asyncio.run(design_room(req))

    if result.input_errors:
        st.error("Please fix these first:\n\n- " + "\n- ".join(result.input_errors))
    elif result.blocked_reason:
        st.error(f"I can only help with furnishing a room. ({result.blocked_reason})")
    elif result.plan is None:
        st.error("The agent didn't return a usable plan. Try again.")
    else:
        enf = result.enforcement
        if result.ok:
            st.success(f"Layout fits! (passed the fit check in round {result.rounds})")
        else:
            st.warning("Couldn't find a layout that passes every check. Showing the closest attempt.")
            for e in enf.errors:
                st.write(f"❌ {e}")

        c1, c2 = st.columns([1, 1])
        with c1:
            st.pyplot(render_floor_plan(room, enf.boxes, title="Proposed layout"))
        with c2:
            st.subheader("The plan")
            st.write(result.plan.summary)
            st.dataframe(pd.DataFrame([{
                "item": i.label, "category": i.category,
                "size (in)": f"{i.w:g} × {i.d:g} × {i.h:g}",
                "price": "owned" if i.owned else (
                    "see link" if i.price is None else
                    f"~${i.price:,.0f} (est.)" if i.price_estimated else f"${i.price:,.0f}"),
                "link": i.url,
            } for i in enf.line_items]), width="stretch", hide_index=True)
            st.metric("New items total", f"~${enf.total_new_cost:,.0f}")
            if any(i.price_estimated for i in enf.line_items):
                st.caption("Prices are estimates generated for this demo, not real IKEA prices. Check the store links.")
            if result.plan.notes:
                st.info(result.plan.notes)
            for w in enf.warnings:
                st.write(f"⚠️ {w}")

        with st.expander("Debug: raw plan and guardrail rejections"):
            st.json(result.plan.model_dump())
            st.write(result.rejections)
