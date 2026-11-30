"""Summarize benchmark CSVs into per-arm tables (markdown + CSV).

    python summarize.py runs/tools_main_hydrogen.csv runs/files_main_hydrogen.csv
"""
import csv
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

NUM = ["input", "cached", "tool_use", "output", "thought", "cost_usd", "cost_uncached", "wall_s", "turns", "calls",
       "first_turn_input", "extra_calls"]
BOOL = ["correct", "tools_ok", "refused", "confident_wrong"]


def load(path):
    from common import PRICES
    rows = [r for r in csv.DictReader(open(path)) if not r.get("error")]
    for r in rows:  # cost with no cache hits, so repeated identical requests don't flatter any arm
        p = PRICES[r["model"]]
        tin = float(r["input"]) + float(r.get("tool_use") or 0)
        tout = float(r["output"]) + float(r["thought"])
        r["cost_uncached"] = (tin * p["input"] + tout * p["output"]) / 1e6
    return rows


def summarize(rows, keys):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    out = []
    for g, rs in sorted(groups.items(), key=lambda kv: [int(x) if x.isdigit() else x for x in kv[0]]):
        row = dict(zip(keys, g))
        row["n"] = len(rs)
        for k in NUM:
            vals = [float(r[k]) for r in rs if r.get(k) not in (None, "")]
            if vals:
                row[k] = round(st.median(vals), 4 if k.startswith("cost") else 1)
        for k in BOOL:
            vals = [r[k] == "True" for r in rs if r.get(k) not in (None, "")]
            if vals:
                row[k] = f"{sum(vals)}/{len(vals)}"
        out.append(row)
    return out


def md(rows):
    cols = list(dict.fromkeys(k for r in rows for k in r))
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(r.get(c, "")) for c in cols) + " |" for r in rows]
    return "\n".join(lines)


def main():
    for path in sys.argv[1:]:
        rows = load(path)
        keys = ["size", "mode"] if "size" in rows[0] else ["arm"]
        s = summarize(rows, keys)
        stem = Path(path).with_suffix("")
        with open(f"{stem}_summary.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(dict.fromkeys(k for r in s for k in r)))
            w.writeheader()
            w.writerows(s)
        print(f"## {Path(path).name} (medians; booleans are counts)\n")
        print(md(s))
        print(f"\nTotal cost of these runs: ${sum(float(r['cost_usd']) for r in rows if r.get('cost_usd')):.2f}"
              f" over {len(rows)} runs\n")
        if "size" in rows[0]:
            print(md(summarize(rows, ["size", "mode", "task"])))
            print()


if __name__ == "__main__":
    main()
