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
| Hybrid search (RAG) | RAG | `core/catalog.py` (filters + BM25 + embeddings), `scripts/build_index.py` |
| Generating charts | Text2SQL | `core/render.py` (floor plan) |

## How it works (code map)

```
app.py                 FastAPI server (API + serves the page)
static/index.html      the web page (plain HTML + JS)
pipeline.py            runs the agent, output guardrail + retry loop
room_agent/agent.py    ADK agents: designer (tools) -> formatter (structured output)
room_agent/tools.py    get_room_brief, search_catalog, check_layout
room_agent/prompts.py  instructions
core/checker.py        deterministic fit checker (overlaps, doors, walkways, ceiling…)
core/budget.py         design rules of thumb -> max size per category
core/catalog.py        catalog + hybrid search
core/render.py         floor plan rendering
core/guardrails.py     input + output guardrails
core/standards.py      Poché clearances + standard sizes
data/catalog.csv       products imported from the IKEA dataset (+ generic TVs)
data/poche_dimensions.csv  Poché furniture standards
scripts/import_ikea.py IKEA dataset -> data/catalog.csv
tests/                 unit tests + a mocked end-to-end agent test (use tests/fixtures)
```

## Data sources

- **Products:** [IKEA furniture dataset](https://huggingface.co/datasets/T-K-233/ikea-furniture) (snapshot 2026-10-28).
  Product names, dimensions and links © IKEA; we link to IKEA instead of showing their photos.
  The dataset has **no prices**, so `scripts/add_synthetic_prices.py` adds **synthetic estimated prices**
  (category base + size + material premium + seeded jitter). They are marked `price_source=synthetic`
  and labeled "est." in the UI. Real prices you type in with `price_source=manual` are kept.
- **Clearances and standard sizes:** [Poché furniture dimensions](https://getpoche.com/data/), CC BY 4.0.

To rebuild the catalog, download only `data/manifest.json` and `data/catalog-0.json` … `catalog-7.json`
from the IKEA dataset into a folder (e.g. `ikea_raw/`, which is git-ignored), then:

```bash
python scripts/import_ikea.py ikea_raw
python scripts/add_synthetic_prices.py
python scripts/build_index.py
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # fill in your GCP project
gcloud auth application-default login
python scripts/build_index.py   # embeds the catalog (re-run when catalog.csv changes)
pytest -q                       # no API calls needed
uvicorn app:app --reload        # then open http://localhost:8000
```

Debug the agent on its own with ADK's dev UI: `adk web` from the repo root, then pick `room_agent`.
(It needs session state set by `pipeline.py`, so use the web app for full runs.)

## Deploy to Cloud Run (continuous deployment from GitHub)

1. In the Cloud Console: Cloud Run → Create service → "Continuously deploy from a repository" → connect this repo.
   Build type **Buildpack**, entrypoint `uvicorn app:app --host 0.0.0.0 --port $PORT`
   (a `Procfile` with the same command is included; the Dockerfile works too).
2. Environment variables: `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, `MODEL`, `GUARDRAIL_MODEL`, `EMBED_MODEL`, `EMBED_DIM=768`.
3. Give the service's service account the **Vertex AI User** role.
4. Allow unauthenticated access so graders can open it, and set request timeout to 300s+ (graders wait up to 5 minutes).
5. Commit `data/catalog_embeddings.json` so the app doesn't re-embed on startup.
