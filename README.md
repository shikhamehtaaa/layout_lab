# RoomWise: A Room Layout Agent

RoomWise plans a furnished room layout that takes in user preferences to suggest and arrange furniture in a feasible plan. You input your room's size, furniture you already own, desired furniture items, style, and a budget. A designer agent searches an IKEA furniture catalog to find the best matches, programmatically tests out placements for each piece on a floor plan, and verifies the layout with a deterministic fit checker that tests for overlaps, blocked doors, and logical spacing. Every plan is re-checked by an output guardrail before you see it, and rejected plans are sent back to the agent to fix. You receive a floor plan image, a shopping list with links and estimated prices, and any warnings to bear in mind.

**Deployed agent:** https://layout-lab-git-28381558149.europe-west1.run.app/#

## Tasks for the grader to try

### Task 1: Furnish a room
**Steps**
1. Open the deployed agent and keep everything at its default.
2. In **Style**, type `warm mid-century, cozy, lots of wood`.
3. Click **Design my room**.

**Expected:** A green "Layout fits!" banner, a floor plan with a sofa, coffee table, TV stand and rug, and an item table with estimated prices totaling $2,000 or less.

### Task 2: Design around furniture you own
**Steps**
1. Reload the page.
2. Click **+ Add item** under "Furniture you already own" and enter Name `Grey sofa`, Category `sofa`, W `84`, D `36`, H `34`.
3. Untick `sofa` under "What do you want?".
4. Set **Budget** to `1500` and click **Design my room**.

**Expected:** The floor plan includes the "Grey sofa", it shows as `owned` in the item table, and the new items total $1,500 or less.

### Task 3: Guardrails block bad input
**Steps**
1. Reload the page. Set the door's **From corner (in)** to `100` and click **Design my room**.
2. Reload the page. Click **+ Add item** under "Furniture you already own" and enter Name `Couch`, Category `sofa`, W `200`, D `36`, H `34`. Click **Design my room**.

**Expected:** Step 1 shows a red "Please fix these first" message that the door runs past the end of the wall. Step 2 shows a red "Please fix these first" message that the couch is longer than the room. Neither produces a floor plan.

## Concepts used

| Concept | Group | Where it lives |
|---|---|---|
| Structured output | Tools and Harnesses | `core/models.py` (`DesignPlan`), `room_agent/agent.py` (formatter `output_schema`) |
| Guardrails | Tools and Harnesses | `core/guardrails.py` (input checks, LLM input classifier, `enforce_plan` output guardrail), `room_agent/agent.py` (`input_guardrail` callback), `pipeline.py` (reject-and-retry loop) |
| RunContext / State | Tools and Harnesses |	`pipeline.py` (session created with the room, owned items, budget and style as state), `room_agent/tools.py` (tools read and write ToolContext.state)
| Hooks | Tools and Harnesses | `room_agent/agent.py` (before_model_callback=input_guardrail on the designer, before_agent_callback=skip_if_blocked on the formatter)
| Hybrid search (RAG) | RAG | `core/catalog.py` (filters + BM25 + embeddings), `scripts/build_index.py` |
| Generating charts | Text2SQL | `core/render.py` (floor plan) |
