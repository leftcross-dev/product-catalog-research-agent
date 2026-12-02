"""Top-1 accuracy of the search_products tool on eval/queries.json. Offline, no API key.

    python -m eval.run_eval                                  # baseline + before/after (alias table off -> on)
    python -m eval.run_eval --change exact_code_bonus=0:1.0  # any ONE SearchConfig field, before:after
    python -m eval.run_eval --sensitivity                    # also sweep the semantic/keyword weight

"got" is what the tool puts first: the auto-selected id, the first clarification
option, or None for no_results. Both runs are written to eval/results/{before,after}.json.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import warnings
from dataclasses import asdict, fields
from pathlib import Path

warnings.filterwarnings("ignore")

import agent.tools as tools
from agent.search import SearchConfig
from catalog import CatalogService

HERE = Path(__file__).parent
QUERIES = json.loads((HERE / "queries.json").read_text(encoding="utf-8"))
RESULTS = HERE / "results"

# Queries with no right answer: the decision rule should say "no_results".
NEGATIVES = ["laptop", "zzzz-no-match", "no", "xqzv", "office chair"]


# -- runs ----------------------------------------------------------------------

async def _call_tool(query: str) -> dict:
    cmd = await tools.search_products.ainvoke(
        {"type": "tool_call", "name": "search_products", "args": {"query": query}, "id": "eval"})
    return json.loads(cmd.update["messages"][0].content)


def run_tool(searcher) -> list[dict]:
    """Run the real tool with `searcher` swapped in (the tool reads the module-level `searcher`)."""
    saved, tools.searcher = tools.searcher, searcher
    try:
        rows = []
        for q in QUERIES:
            out = asyncio.run(_call_tool(q["query"]))
            res = out.get("results") or []
            got = res[0]["id"] if res else None
            conf = out.get("confidence", res[0].get("score") if res else None)
            rows.append({
                "query": q["query"], "expected": q["expected_id"], "got": got,
                "status": out["status"], "confidence": conf,
                "options": [r["id"] for r in res],
                "pass": got == q["expected_id"],
                "ranking_top1": searcher.ranked_ids(q["query"])[0],  # ignores the decision rule
            })
        negatives = {n: asyncio.run(_call_tool(n))["status"] for n in NEGATIVES}
        return rows, negatives
    finally:
        tools.searcher = saved


def run_baseline(svc: CatalogService) -> list[dict]:
    rows = []
    for q in QUERIES:
        hits = svc.search(q["query"], limit=1)
        got = hits[0]["id"] if hits else None
        rows.append({"query": q["query"], "expected": q["expected_id"], "got": got,
                     "pass": got == q["expected_id"]})
    return rows


# -- printing ------------------------------------------------------------------

def table(rows: list[dict], with_status: bool = True) -> None:
    head = f'  {"query":<36} {"expected":<9} {"got":<9}'
    if with_status:
        head += f' {"status":<20} {"conf":>5}'
    print(head + "  result")
    for r in rows:
        line = f'  {r["query"]:<36} {r["expected"]:<9} {str(r["got"]):<9}'
        if with_status:
            conf = "" if r["confidence"] is None else f'{r["confidence"]:.2f}'
            line += f' {r["status"]:<20} {conf:>5}'
        print(line + ("  pass" if r["pass"] else "  FAIL"))


def summary(name: str, rows: list[dict]) -> dict:
    fails = [r["query"] for r in rows if not r["pass"]]
    n_pass = len(rows) - len(fails)
    print(f"{name}: top-1 {n_pass}/{len(rows)}")
    print(f"  failing: {', '.join(fails) if fails else 'none'}")
    return {"top1": n_pass, "total": len(rows), "failing": fails}


def decisions(rows: list[dict], negatives: dict) -> dict:
    by = lambda s: [r for r in rows if r["status"] == s]
    sel, clar, none = by("selected"), by("needs_clarification"), by("no_results")
    wrong_sel = [r for r in sel if not r["pass"]]
    clar_hit = [r for r in clar if r["expected"] in r["options"]]
    clar_miss = [r for r in clar if r["expected"] not in r["options"]]
    print(f"  decisions: auto-select {len(sel)}, needs_clarification {len(clar)}, no_results {len(none)}")
    print(f"    WRONG auto-selects (worst case): {len(wrong_sel)}"
          + "".join(f'\n      !! {r["query"]!r}: picked {r["got"]}, expected {r["expected"]}' for r in wrong_sel))
    print(f"    clarifications with the right product among the options: {len(clar_hit)}/{len(clar)}"
          + "".join(f'\n      {r["query"]!r}: options {r["options"]}' for r in clar))
    if clar_miss:
        print("    clarifications MISSING the right product: " + ", ".join(r["query"] for r in clar_miss))
    if none:
        print("    no_results on a query that has an answer: " + ", ".join(r["query"] for r in none))
    neg_ok = all(s == "no_results" for s in negatives.values())
    print(f"    negatives -> {negatives}{'' if neg_ok else '  <-- should all be no_results'}")
    return {"auto_select": len(sel), "needs_clarification": len(clar), "no_results": len(none),
            "wrong_auto_select": [r["query"] for r in wrong_sel],
            "clarification_contains_expected": len(clar_hit), "negatives": negatives}


def diff(before: list[dict], after: list[dict]) -> None:
    fixed = [(b, a) for b, a in zip(before, after) if not b["pass"] and a["pass"]]
    broke = [(b, a) for b, a in zip(before, after) if b["pass"] and not a["pass"]]
    moved = [(b, a) for b, a in zip(before, after)
             if b["pass"] == a["pass"] and b["status"] != a["status"]]
    print(f"Flipped fail -> pass ({len(fixed)}):")
    for b, a in fixed:
        print(f'  + {a["query"]!r}: {b["got"]} ({b["status"]}) -> {a["got"]} ({a["status"]})')
    print(f"Flipped pass -> fail ({len(broke)}):")
    for b, a in broke:
        print(f'  - {a["query"]!r}: {b["got"]} ({b["status"]}) -> {a["got"]} ({a["status"]})')
    if moved:
        print(f"Same result, different decision ({len(moved)}):")
        for b, a in moved:
            print(f'  ~ {a["query"]!r}: {b["status"]} -> {a["status"]}')


# -- CLI -----------------------------------------------------------------------

def parse_change(spec: str) -> tuple[str, object, object]:
    """'field=before:after' -> (field, before, after), typed like the SearchConfig field."""
    name, _, values = spec.partition("=")
    types = {f.name: type(getattr(SearchConfig(), f.name)) for f in fields(SearchConfig)}
    if name not in types or ":" not in values:
        sys.exit(f"--change must be FIELD=BEFORE:AFTER with FIELD one of {sorted(types)}")
    cast = types[name]
    conv = (lambda v: v.lower() in {"1", "true", "on", "yes"}) if cast is bool else cast
    b, a = values.split(":", 1)
    return name, conv(b), conv(a)


def main(argv=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--change", default="use_aliases=false:true",
                    help="the ONE tuning change, FIELD=BEFORE:AFTER (default: %(default)s)")
    ap.add_argument("--sensitivity", action="store_true", help="also sweep w_semantic 0.3..0.7")
    args = ap.parse_args(argv)
    field, before_val, after_val = parse_change(args.change)

    svc = CatalogService()
    print("=== baseline: CatalogService.search(query, limit=1) ===")
    base = run_baseline(svc)
    table(base, with_status=False)
    summary("baseline", base)

    RESULTS.mkdir(exist_ok=True)
    runs = {}
    for label, value in [("before", before_val), ("after", after_val)]:
        searcher = tools.searcher.with_config(**{field: value})
        print(f"\n=== {label}: hybrid search_products tool, {field}={value} ===")
        rows, negatives = run_tool(searcher)
        table(rows)
        s = summary(label, rows)
        ranking = sum(r["ranking_top1"] == r["expected"] for r in rows)
        print(f"  (ranking alone, ignoring the decision rule: {ranking}/{len(rows)})")
        d = decisions(rows, negatives)
        runs[label] = rows
        out = {"change": {field: value}, "config": asdict(searcher.config),
               "summary": {**s, "ranking_top1": ranking, **d}, "rows": rows}
        (RESULTS / f"{label}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    print(f"\n=== diff: {field} {before_val} -> {after_val} ===")
    diff(runs["before"], runs["after"])
    print(f"\nSaved {RESULTS / 'before.json'} and {RESULTS / 'after.json'}")

    if args.sensitivity:
        print("\nweight sensitivity (after config, tool top-1):")
        for w in (0.3, 0.4, 0.5, 0.6, 0.7):
            s = tools.searcher.with_config(**{field: after_val, "w_semantic": w, "w_keyword": 1 - w})
            rows, _ = run_tool(s)
            print(f"  w_semantic={w:.1f} w_keyword={1 - w:.1f}: {sum(r['pass'] for r in rows)}/{len(rows)}")


if __name__ == "__main__":
    main()
