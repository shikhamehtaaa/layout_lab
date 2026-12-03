# RoomWise: A Room Layout Agent

RoomWise plans a furnished room layout that takes in user preferences to suggest and arrange furniture in a feasible plan. You input your room's size, furniture you already own, desired furniture items, style, and a budget. A designer agent searches an IKEA furniture catalog to find the best matches, programmatically tests out placements for each piece on a floor plan, and verifies the layout with a deterministic fit checker that tests for overlaps, blocked doors, and logical spacing. Every plan is re-checked by an output guardrail before you see it, and rejected plans are sent back to the agent to fix. You receive a floor plan image, a shopping list with links and estimated prices, and any warnings to keep in mind.

**Deployed agent:** https://layout-lab-git-28381558149.europe-west1.run.app/#

### Default inputs

Every task starts from a freshly loaded page. These are the values the form starts with:

| Section | Field | Default |
|---|---|---|
| Room | Width (W→E) / Length (S→N) / Ceiling | 10 ft / 10 ft / 12 ft |
| Door | Wall / From corner / Width | south / 6 in / 32 in |
| Window | Room has a window | checked |
| | Wall / From corner / Width / Sill height | north / 36 in / 48 in / 30 in |
| What do you want? | Selected | Sofa, Coffee table, TV stand, TV, Rug |
| | Not selected | Armchair, Ottoman, Side table, Bookshelf, Floor lamp, Table lamp, Wall art |
| Style | | empty |
| Budget for new items | | $2,000 |
| Furniture you already own | | none |
| Anything else? | | empty |

## Tasks for the grader to try

### Task 1: Furnish a room
**Steps**
1. Open the deployed agent and keep everything at its default.
2. In **Style**, type `warm mid-century, cozy, lots of wood`.
3. Click **Design my room**.

**Expected:** 
- A green "Layout fits!" banner.
- A floor plan of the 10 × 10 ft room with a sofa, coffee table, TV stand and rug placed inside the walls,
  with nothing overlapping, the door swing clear and the coffee table in front of the sofa.
- An item table listing those items with size, an estimated price, and a link to the IKEA product page.
- A total of $2,000 or less.

### Task 2: Design around furniture you own
**Steps**
1. Reload the page.
2. Click **+ Add item** under "Furniture you already own" and enter Name `Grey sofa`, Category `sofa`, W `84`, D `36`, H `34`.
3. Under **What do you want? → Seating**, click **Sofa** to deselect it (it changes from ✓ to +).
4. Set **Budget for new items** to `1500`.
5. Click **Design my room**.

**Expected**
- A green "Layout fits!" banner.
- The floor plan includes a piece labeled "Grey sofa" and the other pieces are arranged around it.
- In the item table, Grey sofa shows "owned" instead of a price.
- New items have a total $1,500 or less because the owned sofa isn't included.

### Task 3: Guardrails block bad input
**Steps**
1. Reload the page. Set the door's **From corner (in)** to `100` and click **Design my room**.
2. Reload the page. Click **+ Add item** under "Furniture you already own" and enter Name `Couch`, Category `sofa`, W `200`, D `36`, H `34`. Click **Design my room**.

**Expected**
1. A red "Please fix these first" message: "The door on the south wall runs past the end of the wall."
2. A red "Please fix these first" message: "Your Couch is longer than the room itself."

## Concepts used

| Concept | Group | Where it lives |
|---|---|---|
| Structured output | Tools and Harnesses | `core/models.py` (`DesignPlan`), `room_agent/agent.py` (formatter `output_schema`) |
| Guardrails | Tools and Harnesses | `core/guardrails.py` (input checks, LLM input classifier, `enforce_plan` output guardrail), `room_agent/agent.py` (`input_guardrail` callback), `pipeline.py` (reject-and-retry loop) |
| RunContext / State | Tools and Harnesses |	`pipeline.py` (session created with the room, owned items, budget and style as state), `room_agent/tools.py` (tools read and write ToolContext.state)
| Hooks | Tools and Harnesses | `room_agent/agent.py` (before_model_callback=input_guardrail on the designer, before_agent_callback=skip_if_blocked on the formatter)
| Hybrid search (RAG) | RAG | `core/catalog.py` (filters + BM25 + embeddings), `scripts/build_index.py` |
| Generating charts | Text2SQL | `core/render.py` (floor plan) |
