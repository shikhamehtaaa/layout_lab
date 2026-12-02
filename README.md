# Fits: a room layout agent

Fits plans a furnished room layout that actually fits. You enter your room's size, door, window, furniture you already own, what you want, a style and a budget. An AI designer agent searches an IKEA furniture catalog, places each piece on a floor plan in exact inches, and checks the layout with a deterministic fit checker that tests for overlaps, blocked doors and unreachable furniture. Every plan is re-checked by an output guardrail before you see it, and rejected plans are sent back to the agent to fix. You get a floor plan image, a shopping list with links and estimated prices, and warnings.

**Deployed agent:** https://layout-lab-git-28381558149.europe-west1.run.app/#

## Tasks for the grader to try

1. **Task 1: Furnish an empty room**
   - Steps:
   - Open the deployed agent link above.
   - Keep everything at its default.
   - In Style, type warm mid-century, cozy, lots of wood.
   - Click Design my room.
   - Expected: 
2. **Task 2: Design around furniture you already own**
   - Steps:
   - Reload the page so everything is back to the defaults.
   - Under Furniture you already own, click + Add item and enter: Name Grey sofa, Category sofa, W 84, D 36, H 34.
   - Under What do you want?, untick sofa (leave rug, tv stand, tv and coffee table ticked).
   - Set Style to modern, minimal and Budget to 1500.
   - Click Design my room.
   - Expected: …
3. **Task 3: Guardrails stop bad input**
   - Steps: …
   - Expected: …

## Concepts used

| Concept | Group | Where it lives |
|---|---|---|
| Structured output | Tools and Harnesses | `core/models.py` (`DesignPlan`), `room_agent/agent.py` (formatter `output_schema`) |
| Guardrails | Tools and Harnesses | `core/guardrails.py` (input checks, LLM input classifier, `enforce_plan` output guardrail), `room_agent/agent.py` (`input_guardrail` callback), `pipeline.py` (reject-and-retry loop) |
| RunContext / State | Tools and Harnesses |	`pipeline.py` (session created with the room, owned items, budget and style as state), `room_agent/tools.py` (tools read and write ToolContext.state)
| Hooks | Tools and Harnesses | `room_agent/agent.py` (before_model_callback=input_guardrail on the designer, before_agent_callback=skip_if_blocked on the formatter)
| Hybrid search (RAG) | RAG | `core/catalog.py` (filters + BM25 + embeddings), `scripts/build_index.py` |
| Generating charts | Text2SQL | `core/render.py` (floor plan) |
