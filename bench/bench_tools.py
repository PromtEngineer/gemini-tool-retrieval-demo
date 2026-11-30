"""Experiment 1: static tool loading vs tool retrieval, at several catalog sizes.

For each catalog size, mode, task and repeat, run a small agent loop until the
model answers, executing function calls against mocked results. Logs every
interaction and writes one row per run to runs/tools_<tag>.csv.

    python bench_tools.py --sizes 13,30,80,150 --runs 5
"""
import argparse
import csv
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from catalog import TASKS, build_catalog, deferred, subset
from common import ROOT, add_usage, client, cost, save_json, to_dict, usage

SYSTEM = ("You are an operations assistant for Northwind Robotics with access to company tools. "
          "Use tools to complete the user's task, then reply with a short final answer. "
          "Today is Tuesday, 2026-11-24.")
MAX_TURNS = 10


def run_one(c, model, tools, task, log_dir):
    calls, turns, log = [], [], []
    total = {}
    prev, inp = None, task["prompt"]
    text = ""
    t0 = time.perf_counter()
    for turn in range(MAX_TURNS):
        kw = dict(model=model, input=inp, tools=tools, system_instruction=SYSTEM)
        if prev:
            kw["previous_interaction_id"] = prev
        t = time.perf_counter()
        r = c.interactions.create(**kw)
        dt = time.perf_counter() - t
        u = usage(r)
        total = add_usage(total, u)
        steps = [to_dict(s) for s in r.steps or []]
        turns.append({"turn": turn, "latency_s": round(dt, 2), **{k: v for k, v in u.items() if k != "raw"}})
        log.append({"turn": turn, "status": r.status, "steps": steps, "usage": u["raw"]})
        searches = [s for s in steps if s.get("type") == "tool_search_call"]
        for s in searches:
            turns[-1].setdefault("searched", []).extend(s.get("arguments", {}).get("function_names", []))
        fcs = [s for s in r.steps or [] if s.type == "function_call"]
        if not fcs:
            text = r.output_text or ""
            break
        results = []
        for fc in fcs:
            args = to_dict(fc.arguments) or {}
            calls.append({"name": fc.name, "args": args})
            res = task["mocks"].get(fc.name, {"status": "ok", "results": []})
            results.append({"type": "function_result", "name": fc.name, "call_id": fc.id,
                            "result": [{"type": "text", "text": json.dumps(res)}]})
        prev, inp = r.id, results
    wall = time.perf_counter() - t0
    names = [c_["name"] for c_ in calls]
    alt = task.get("alt_ok", {})
    tools_ok = all(n in names or any(a in names for a in alt.get(n, [])) for n in task["needs"])
    allowed = set(task["needs"]) | {a for v in alt.values() for a in v}
    extra = [n for n in names if n not in allowed]
    try:
        correct = bool(task["check"](calls, text))
    except Exception:
        correct = False
    save_json(log_dir, {"calls": calls, "turns": turns, "final_text": text, "log": log})
    return {"turns": len(turns), "wall_s": round(wall, 2), "tools_ok": tools_ok, "extra_calls": len(extra),
            "extra_names": ";".join(extra), "correct": correct, "first_turn_input": turns[0]["input"],
            "searched": ";".join(s for t in turns for s in t.get("searched", [])), **total}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemini-4-hydrogen")
    ap.add_argument("--sizes", default="13,30,80,150")
    ap.add_argument("--modes", default="static,deferred")
    ap.add_argument("--tasks", default="all")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--tag", default=time.strftime("%Y%m%d_%H%M"))
    a = ap.parse_args()

    c = client()
    cat = build_catalog()
    tasks = TASKS if a.tasks == "all" else [t for t in TASKS if t["id"] in a.tasks.split(",")]
    out_dir = ROOT / "runs" / f"tools_{a.tag}"
    jobs = []
    for size in map(int, a.sizes.split(",")):
        base = subset(size, cat)
        for mode in a.modes.split(","):
            tools = base if mode == "static" else deferred(base)
            for task in tasks:
                for rep in range(a.runs):
                    jobs.append((size, mode, task, rep, tools))

    rows, fields = [], None
    csv_path = ROOT / "runs" / f"tools_{a.tag}.csv"

    def work(j):
        size, mode, task, rep, tools = j
        log = out_dir / f"{size}_{mode}_{task['id']}_{rep}.json"
        for attempt in range(3):
            try:
                res = run_one(c, a.model, tools, task, log)
                break
            except Exception as e:  # retry transient errors, record the last one
                err = str(e)[:300]
                time.sleep(5 * (attempt + 1))
        else:
            res = {"error": err}
        row = {"model": a.model, "size": size, "mode": mode, "task": task["id"], "rep": rep, **res}
        if "input" in res:
            row["cost_usd"] = round(cost(a.model, res), 6)
        return row

    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(work, j) for j in jobs]
        for i, f in enumerate(as_completed(futs), 1):
            row = f.result()
            rows.append(row)
            print(f"[{i}/{len(jobs)}] {row['size']:>3} {row['mode']:<8} {row['task']:<20} "
                  f"in={row.get('input', '-'):>7} tool_use={row.get('tool_use', '-'):>6} "
                  f"ok={row.get('correct', row.get('error'))} {row.get('wall_s', '')}s", flush=True)
            fields = sorted({k for r in rows for k in r}, key=lambda k: (k not in row, k))
            with open(csv_path, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=fields)
                w.writeheader()
                w.writerows(rows)
    print("wrote", csv_path)


if __name__ == "__main__":
    main()
