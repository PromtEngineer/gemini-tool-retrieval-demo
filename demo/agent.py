"""One agent, three setups, one data-heavy task.

    python agent.py --mode static          # all 150 tool schemas loaded, the model calls tools directly
    python agent.py --mode retrieval       # tool retrieval: schemas load on demand, direct calls
    python agent.py --mode retrieval_code  # tool retrieval finds the tools, code mode runs them in a sandbox

Task: count open support tickets from gold-tier EMEA customers by priority and post it to Slack.
That needs a join across two paged APIs (240 customers, 1,500 tickets), which is where
intermediate results pile up in the context window.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "bench"))
sys.path.insert(0, str(HERE))

import mockapi  # noqa: E402
from catalog import build_catalog, deferred  # noqa: E402
from common import add_usage, client, cost, to_dict, usage  # noqa: E402

TASK = ("Count the open support tickets from our gold-tier customers in EMEA, broken down by priority, "
        "and post the counts to the #support-leads Slack channel.")
BASE_SYSTEM = ("You are an operations assistant for Northwind Robotics with access to company tools. "
               "Complete the user's task, then reply with a short final answer. Today is 2026-11-24.")
CODE_SYSTEM = BASE_SYSTEM + (
    " To use company tools, first use tool search to find the tools you need and read their parameters. "
    "Do not call company tools directly. Instead, write one Python program that calls them and pass it to "
    "run_code. Inside the program, every company tool is a Python function with the same name and keyword "
    "arguments, and it returns a dict. Only what the program prints comes back to you, so print only the "
    "results you need.")
RUN_CODE = {
    "type": "function", "name": "run_code",
    "description": "Run a Python 3 program in a sandbox where every company tool is available as a Python "
                   "function. Returns only the program's printed output.",
    "parameters": {"type": "object", "properties": {
        "code": {"type": "string", "description": "A complete Python program. Use print() for results."}},
        "required": ["code"]},
}
MAX_TURNS = 30


def run_sandbox(code, calls_log):
    """Run model-written code in a separate Python process with the mock API importable.

    A demo sandbox only: a separate process, a temp working directory and a timeout.
    Production code mode needs a real isolate (container, gVisor, V8 isolate, and so on).
    """
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "prog.py"
        prog.write_text(f"import sys\nsys.path.insert(0, {str(HERE)!r})\nfrom mockapi import *\n\n{code}\n")
        env = {"PATH": os.environ.get("PATH", ""), "CALLS_LOG": calls_log}
        try:
            p = subprocess.run([sys.executable, "-I", str(prog)], cwd=d, env=env, capture_output=True,
                               text=True, timeout=60)
            out = p.stdout + (("\nSTDERR:\n" + p.stderr[-2000:]) if p.returncode else "")
        except subprocess.TimeoutExpired:
            out = "Error: the program timed out after 60 seconds."
    return out[:8000]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["static", "retrieval", "retrieval_code"], required=True)
    ap.add_argument("--model", default="gemini-4-hydrogen")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()

    catalog = build_catalog()
    if a.mode == "static":
        tools, system = catalog, BASE_SYSTEM
    elif a.mode == "retrieval":
        tools, system = deferred(catalog), BASE_SYSTEM
    else:
        tools, system = deferred(catalog) + [RUN_CODE], CODE_SYSTEM

    out_dir = HERE / "runs"
    out_dir.mkdir(exist_ok=True)
    stem = f"{a.mode}{'_' + a.tag if a.tag else ''}_{time.strftime('%H%M%S')}"
    calls_log = str(out_dir / f"{stem}.calls.jsonl")
    os.environ["CALLS_LOG"] = calls_log

    c = client()
    prev, inp, total, transcript = None, TASK, {}, []
    t0 = time.perf_counter()
    for turn in range(MAX_TURNS):
        kw = dict(model=a.model, input=inp, tools=tools, system_instruction=system)
        if prev:
            kw["previous_interaction_id"] = prev
        r = c.interactions.create(**kw)
        u = usage(r)
        total = add_usage(total, u)
        steps = [to_dict(s) for s in r.steps or []]
        print(f"\n--- turn {turn}: input {u['input']:,} tokens (cached {u['cached']:,}), "
              f"search calls {u['tool_use']:,} tokens")
        for s in steps:
            if s.get("type") == "tool_search_call":
                print("  tool_search ->", s.get("arguments", {}).get("function_names"))
            elif s.get("type") == "function_call" and s.get("name") == "run_code":
                print("  run_code:\n" + "\n".join("    | " + ln for ln in s["arguments"]["code"].splitlines()))
            elif s.get("type") == "function_call":
                print("  call", s.get("name"), json.dumps(s.get("arguments"))[:160])
        transcript.append({"turn": turn, "usage": u["raw"], "steps": steps})
        fcs = [s for s in r.steps or [] if s.type == "function_call"]
        if not fcs:
            print("\nFINAL:", r.output_text)
            break
        results = []
        for fc in fcs:
            args = to_dict(fc.arguments) or {}
            if fc.name == "run_code":
                res_text = run_sandbox(args.get("code", ""), calls_log)
                print("  sandbox printed:", res_text[:600].replace("\n", " | "))
            else:
                res_text = json.dumps(mockapi.call(fc.name, args))
                print(f"  -> {len(res_text):,} chars back into context")
            results.append({"type": "function_result", "name": fc.name, "call_id": fc.id,
                            "result": [{"type": "text", "text": res_text}]})
        prev, inp = r.id, results
    wall = time.perf_counter() - t0

    calls = [json.loads(x) for x in Path(calls_log).read_text().splitlines()] if Path(calls_log).exists() else []
    posts = [x for x in calls if x["name"] == "slack_post_message"]
    exp = mockapi.expected()
    posted = posts[-1]["args"]["text"] if posts else ""
    correct = bool(posts) and all(str(v) in posted for v in exp.values())
    summary = {"mode": a.mode, "model": a.model, "turns": turn + 1, "wall_s": round(wall, 1),
               "api_calls_run": len(calls), **total, "cost_usd": round(cost(a.model, total), 4),
               "expected": exp, "posted": posted, "correct_counts_posted": correct}
    (out_dir / f"{stem}.json").write_text(json.dumps({"summary": summary, "transcript": transcript}, indent=2,
                                                     default=str))
    print("\nSUMMARY", json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
