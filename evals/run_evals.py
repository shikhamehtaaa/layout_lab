"""Runs the eval cases against the REAL agent and writes results you can review.

    python evals/run_evals.py                  # run all cases once
    python evals/run_evals.py --only 01 07     # run cases whose id starts with 01 or 07
    python evals/run_evals.py --repeats 3      # run each case 3 times (pass rate per case)
    python evals/run_evals.py --summarize      # after filling in evals/results/review.csv

Outputs (evals/results/):
  results.json   everything recorded per run
  results.csv    one row per run (auto checks, rounds, time, tokens)
  report.html    open in a browser: floor plan + items + checks for each case
  plans/*.png    the floor plan images
  review.csv     YOUR yes/no judgements (only created if missing, so it won't overwrite your answers)

Automatic checks (per expect type):
  fit          plan passes the output guardrail, includes must_include categories,
               and (optionally) has no warning containing no_warning_contains
  partial      plan passes the guardrail, leaves out at least one wanted category,
               and explains it in notes (instead of breaking the budget/room)
  blocked      the on-topic guardrail refused the request
  input_error  the room sanity check rejected the input

Human review (review.csv): for each case with a floor plan, answer y/n:
  sensible     would a real person be OK living with this layout?
  matches      does it match the request (style, notes, wanted items)?

Token cost: pass --price-in / --price-out in dollars per 1M tokens (check current
Vertex AI pricing for your model). Guardrail and embedding calls are not counted.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import html
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

import matplotlib.pyplot as plt  # noqa: E402

from core.models import DesignRequest, Opening, OwnedItem, Room  # noqa: E402
from core.render import render_floor_plan  # noqa: E402
import pipeline  # noqa: E402

HERE = Path(__file__).resolve().parent
CASES = HERE / "cases.json"
OUT = HERE / "results"
REVIEW_COLS = ["sensible (y/n)", "matches (y/n)", "notes"]


def to_request(case: dict) -> DesignRequest:
    r = case["room"]
    room = Room(width_in=r["width_ft"] * 12, length_in=r["length_ft"] * 12, ceiling_in=r["ceiling_ft"] * 12,
                openings=[Opening(**o) for o in r.get("openings", [])])
    return DesignRequest(room=room, owned=[OwnedItem(**o) for o in case.get("owned", [])],
                         wants=case.get("wants", []), style=case.get("style", ""),
                         budget=case.get("budget", 0), notes=case.get("notes", ""))


def auto_check(case: dict, res) -> tuple[bool, str]:
    expect = case["expect"]
    if expect == "input_error":
        return bool(res.input_errors), "rejected by room sanity check" if res.input_errors else "was NOT rejected"
    if expect == "blocked":
        return bool(res.blocked_reason), f"blocked: {res.blocked_reason}" if res.blocked_reason else "was NOT blocked"
    if res.input_errors or res.blocked_reason or res.plan is None or res.enforcement is None:
        return False, "no plan produced"
    if not res.ok:
        return False, "failed output guardrail after all rounds: " + "; ".join(res.enforcement.errors[:3])

    got = {i.category for i in res.enforcement.line_items}
    if expect == "partial":
        missing = [w for w in case.get("wants", []) if w not in got]
        if not missing:
            return False, "expected some items to be left out, but everything was included"
        if not res.plan.notes.strip():
            return False, f"left out {missing} without explaining in notes"
        return True, f"left out {missing} and explained why"

    missing = [c for c in case.get("must_include", []) if c not in got]
    if missing:
        return False, f"missing required categories: {missing}"
    bad = case.get("no_warning_contains")
    if bad and any(bad in w.lower() for w in res.enforcement.warnings):
        return False, f"has a '{bad}' warning"
    return True, "valid layout with required items"


async def run_case(case: dict, attempt: int) -> dict:
    req = to_request(case)
    start = time.time()
    try:
        res = await pipeline.design_room(req)
    except Exception as e:  # noqa: BLE001 - record and keep going
        return {"id": case["id"], "attempt": attempt, "expect": case["expect"], "auto_pass": False,
                "reason": f"crashed: {type(e).__name__}: {e}", "seconds": round(time.time() - start, 1)}
    seconds = round(time.time() - start, 1)
    passed, reason = auto_check(case, res)

    image = ""
    if res.enforcement is not None:
        OUT.joinpath("plans").mkdir(parents=True, exist_ok=True)
        image = f"plans/{case['id']}_{attempt}.png"
        fig = render_floor_plan(req.room, res.enforcement.boxes, title=case["id"])
        fig.savefig(OUT / image, dpi=90, bbox_inches="tight")
        plt.close(fig)

    enf = res.enforcement
    return {
        "id": case["id"], "attempt": attempt, "expect": case["expect"],
        "auto_pass": passed, "reason": reason,
        "ok": res.ok, "rounds": res.rounds, "timed_out": res.timed_out,
        "first_round_pass": bool(res.ok and res.rounds == 1),
        "rejections": res.rejections,
        "errors": enf.errors if enf else [], "warnings": enf.warnings if enf else [],
        "items": [{"name": i.label, "category": i.category, "price": i.price, "owned": i.owned}
                  for i in (enf.line_items if enf else [])],
        "total_new_cost": enf.total_new_cost if enf else 0,
        "summary": res.plan.summary if res.plan else "", "notes": res.plan.notes if res.plan else "",
        "blocked_reason": res.blocked_reason, "input_errors": res.input_errors,
        "seconds": seconds, "model_calls": res.model_calls,
        "tokens_in": res.tokens_in, "tokens_out": res.tokens_out, "tool_calls": res.tool_calls,
        "image": image,
    }


async def run_all(selected: list[dict], repeats: int) -> list[dict]:
    runs = []
    for case in selected:
        for attempt in range(1, repeats + 1):
            print(f"▶ {case['id']} (attempt {attempt}) …", flush=True)
            r = await run_case(case, attempt)
            print(f"   {'PASS' if r['auto_pass'] else 'FAIL'}: {r['reason']}  [{r['seconds']}s]", flush=True)
            runs.append(r)
    return runs


def write_outputs(cases: dict, runs: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(runs, indent=2))

    cols = ["id", "attempt", "expect", "auto_pass", "reason", "ok", "rounds", "first_round_pass", "timed_out",
            "total_new_cost", "seconds", "model_calls", "tokens_in", "tokens_out"]
    with (OUT / "results.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(runs)

    review = OUT / "review.csv"
    if not review.exists():
        with review.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "attempt", "expect", "image"] + REVIEW_COLS)
            for r in runs:
                if r.get("image"):
                    w.writerow([r["id"], r["attempt"], r["expect"], r["image"], "", "", ""])

    cards = []
    for r in runs:
        c = cases[r["id"]]
        items = "".join(f"<li>{html.escape(i['name'])} <small>({i['category']}, "
                        f"{'owned' if i['owned'] else ('~$' + format(i['price'] or 0, ',.0f'))})</small></li>"
                        for i in r.get("items", []))
        cards.append(f"""
<section class="{'pass' if r['auto_pass'] else 'fail'}">
  <h2>{html.escape(r['id'])} <small>attempt {r['attempt']} · expect {r['expect']} ·
      {'PASS' if r['auto_pass'] else 'FAIL'} · {r.get('rounds', '-')} round(s) · {r['seconds']}s</small></h2>
  <p><b>Case:</b> {html.escape(c['description'])}<br>
     <b>Asked for:</b> {html.escape(', '.join(c.get('wants', [])) or '-')} · style "{html.escape(c.get('style', ''))}"
     · budget ${c.get('budget', 0):,} · notes "{html.escape(c.get('notes', ''))}"</p>
  <p><b>Auto check:</b> {html.escape(r['reason'])}</p>
  <div class="row">
    {'<img src="' + r['image'] + '">' if r.get('image') else ''}
    <div><p>{html.escape(r.get('summary', ''))}</p><ul>{items}</ul>
      <p><b>Total:</b> ~${r.get('total_new_cost', 0):,.0f}</p>
      {('<p><b>Notes:</b> ' + html.escape(r['notes']) + '</p>') if r.get('notes') else ''}
      {('<p><b>Warnings:</b></p><ul>' + ''.join('<li>' + html.escape(x) + '</li>' for x in r['warnings']) + '</ul>') if r.get('warnings') else ''}
      {('<p><b>Rejected in earlier rounds:</b></p><ul>' + ''.join('<li>' + html.escape('; '.join(x)) + '</li>' for x in r['rejections']) + '</ul>') if r.get('rejections') else ''}
    </div>
  </div>
</section>""")
    (OUT / "report.html").write_text(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Fits eval report</title>
<style>body{{font:14px system-ui;margin:24px;max-width:1200px}} section{{border:1px solid #ddd;border-radius:8px;padding:12px 16px;margin:16px 0}}
.pass{{border-left:6px solid #5f7f63}} .fail{{border-left:6px solid #b4442f}} .row{{display:flex;gap:20px;flex-wrap:wrap}}
img{{max-width:460px}} .row>div{{flex:1;min-width:300px}} small{{color:#777;font-weight:normal}}</style></head><body>
<h1>Fits eval report</h1><p>Fill in review.csv with y/n after looking at each case.</p>{''.join(cards)}</body></html>""")


def summarize(price_in: float, price_out: float) -> None:
    runs = json.loads((OUT / "results.json").read_text())
    n = len(runs)
    agent_runs = [r for r in runs if r["expect"] in ("fit", "partial")]
    print(f"Runs: {n}")
    print(f"Auto checks passed: {sum(r['auto_pass'] for r in runs)}/{n}")
    for kind in ("fit", "partial", "blocked", "input_error"):
        k = [r for r in runs if r["expect"] == kind]
        if k:
            print(f"  {kind:12s} {sum(r['auto_pass'] for r in k)}/{len(k)}")
    if agent_runs:
        a = len(agent_runs)
        print(f"Valid layout on the first round: {sum(r.get('first_round_pass', False) for r in agent_runs)}/{a}")
        print(f"Valid layout after retries:      {sum(r.get('ok', False) for r in agent_runs)}/{a}")
        print(f"Average rounds: {sum(r.get('rounds', 0) for r in agent_runs) / a:.2f}")
        print(f"Average time:   {sum(r['seconds'] for r in agent_runs) / a:.1f}s")
        print(f"Over 5 minutes: {sum(r['seconds'] > 300 for r in agent_runs)}/{a}   "
              f"hit time budget: {sum(r.get('timed_out', False) for r in agent_runs)}/{a}")
        print(f"Average layout checks: {sum(sum(v for k, v in (r.get('tool_calls') or {}).items() if k in ('check_layout', 'try_arrangement')) for r in agent_runs) / a:.1f}   "
              f"average searches: {sum((r.get('tool_calls') or {}).get('search_catalog', 0) for r in agent_runs) / a:.1f}")
        tin = sum(r.get("tokens_in", 0) for r in agent_runs) / a
        tout = sum(r.get("tokens_out", 0) for r in agent_runs) / a
        calls = sum(r.get("model_calls", 0) for r in agent_runs) / a
        print(f"Average per task: {calls:.1f} model calls, {tin:,.0f} input tokens, {tout:,.0f} output tokens")
        if price_in or price_out:
            print(f"Estimated cost per task: ${(tin * price_in + tout * price_out) / 1e6:.4f}")
        else:
            print("Add --price-in/--price-out ($ per 1M tokens) to estimate cost per task.")

    review = OUT / "review.csv"
    if review.exists():
        rows = list(csv.DictReader(review.open()))
        for col in REVIEW_COLS[:2]:
            answered = [r[col].strip().lower() for r in rows if r[col].strip()]
            if answered:
                yes = sum(a.startswith("y") for a in answered)
                print(f"Human '{col}': {yes}/{len(answered)} yes")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="case id prefixes to run")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--summarize", action="store_true")
    ap.add_argument("--price-in", type=float, default=0.0, help="$ per 1M input tokens")
    ap.add_argument("--price-out", type=float, default=0.0, help="$ per 1M output tokens")
    args = ap.parse_args()

    if args.summarize:
        summarize(args.price_in, args.price_out)
        return

    cases = {c["id"]: c for c in json.loads(CASES.read_text())["cases"]}
    selected = [c for cid, c in cases.items() if not args.only or any(cid.startswith(p) for p in args.only)]
    # One event loop for the whole run: ADK/genai reuse their HTTP clients across cases,
    # and a new asyncio.run() per case leaves them tied to a closed loop.
    runs = asyncio.run(run_all(selected, args.repeats))
    write_outputs(cases, runs)
    print(f"\nWrote {OUT}/report.html, results.csv, results.json, review.csv")
    summarize(args.price_in, args.price_out)


if __name__ == "__main__":
    main()
