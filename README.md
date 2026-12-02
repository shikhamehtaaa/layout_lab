# Fits: a room layout agent

Fits plans a furnished room layout that actually fits. You enter your room's size, door, window, furniture you already own, what you want, a style and a budget. An AI designer agent searches an IKEA furniture catalog, places each piece on a floor plan in exact inches, and checks the layout with a deterministic fit checker that tests for overlaps, blocked doors and unreachable furniture. Every plan is re-checked by an output guardrail before you see it, and rejected plans are sent back to the agent to fix. You get a floor plan image, a shopping list with links and estimated prices, and warnings.

**Deployed agent:** https://layout-lab-git-28381558149.europe-west1.run.app/#

## Tasks for the grader to try

> TODO: fill these in once the agent works end to end. Give the exact steps and what the grader should see.

1. **TODO (e.g. furnish a small square room)**
   - Steps: …
   - Expected: …
2. **TODO (e.g. design around furniture you already own)**
   - Steps: …
   - Expected: …
3. **TODO (e.g. a room where something can't fit / an off-topic request is blocked)**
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
