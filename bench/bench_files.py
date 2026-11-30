"""Experiment 2: whole files vs sliced files.

Arms (each repeated --runs times):
  PDF question: "How many Atlas robots shipped in Q3 FY2026?" (number is only in the chart image, page 117)
    pdf_whole       whole 160-page PDF, default processing
    pdf_text_only   every page as extracted text only (cheap, but can't see the chart)
    pdf_skim_zoom   call 1: text skim of all pages finds the page; call 2: that page as a high-res image
    pdf_toc_zoom    call 1: text of pages 1-3 (contents, list of figures); call 2: the page as a high-res image
    pdf_agent       the model gets a read_report_pages tool and decides what to load
  Spreadsheet question 1: "EMEA revenue in Q3 FY2026?"
    xlsx_whole      whole workbook (includes an 8,000-row Transactions tab)
    xlsx_slice      sheet 2, A1:F6 only
  Spreadsheet question 2 (the trap): "FY2026 EBITDA excluding the management adjustment?"
    trap_tab1_data  Summary tab, values only: the override in Assumptions!B14 is invisible
    trap_tab1_formulas  Summary tab, values + formulas: the reference to B14 shows, its value doesn't
    trap_agent      a read_workbook tool, so the model can follow the reference
    trap_whole      whole workbook

    python bench_files.py --runs 5
"""
import argparse
import csv
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from common import ROOT, add_usage, client, cost, save_json, to_dict, usage

DATA = ROOT / "data"
ANS = json.loads((DATA / "answers.json").read_text())
PDF_MIME = "application/pdf"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

Q_PDF = "In the Northwind Robotics FY2026 annual report, how many Atlas robots shipped in Q3? Answer with the number."
Q_EMEA = "In the Northwind FY2026 model, what was EMEA revenue in Q3 (USD thousands)? Answer with the number."
Q_TRAP = ("In the Northwind FY2026 model, what is full-year EBITDA excluding any management adjustment "
          "(USD thousands)? Answer with the number.")


def upload(c):
    cache = ROOT / "runs" / "uploads.json"
    if cache.exists():
        up = json.loads(cache.read_text())
        if time.time() - up["t"] < 40 * 3600:
            return up
    pdf = c.files.upload(file=str(DATA / ANS["pdf"]["file"]), config={"mime_type": PDF_MIME})
    xlsx = c.files.upload(file=str(DATA / ANS["xlsx"]["file"]), config={"mime_type": XLSX_MIME})
    for f in (pdf, xlsx):
        while getattr(f, "state", None) and str(f.state).endswith("PROCESSING"):
            time.sleep(2)
            f = c.files.get(name=f.name)
    up = {"t": time.time(), "pdf": pdf.uri, "xlsx": xlsx.uri}
    save_json(cache, up)
    return up


def pdf_block(uri, start=None, end=None, layers=None, resolution=None):
    b = {"type": "document", "uri": uri, "mime_type": PDF_MIME}
    if resolution:
        b["resolution"] = resolution
    if layers or start or end:
        po = {}
        if start:
            po["start_page"] = start
        if end:
            po["end_page"] = end
        if layers:
            po["content_layers"] = layers
        b["processing"] = {"type": "static", "page_options": po}
    return b


def xlsx_block(uri, sheet=None, cells=None, layers=None):
    b = {"type": "document", "uri": uri, "mime_type": XLSX_MIME}
    so = {}
    if sheet:
        so["sheet_index"] = sheet
    if cells:
        so["visible_cells"] = cells
    if layers:
        so["content_layers"] = layers
    if so:
        b["processing"] = {"type": "static", "spreadsheet_options": so}
    return b


def has_num(text, n):
    t = (text or "").replace(",", "")
    return re.search(rf"(?<!\d){n}(?!\d)", t) is not None


class Run:
    def __init__(self, c, model):
        self.c, self.model = c, model
        self.total, self.turns, self.log = {}, [], []

    def call(self, **kw):
        t = time.perf_counter()
        r = self.c.interactions.create(model=self.model, **kw)
        dt = time.perf_counter() - t
        u = usage(r)
        self.total = add_usage(self.total, u)
        self.turns.append({"latency_s": round(dt, 2), **{k: v for k, v in u.items() if k != "raw"},
                           "by_modality": u["raw"].get("input_tokens_by_modality")})
        self.log.append({"steps": [to_dict(s) for s in r.steps or []], "usage": u["raw"]})
        return r


def agent_loop(run, prompt, tools, handler, max_turns=8):
    r = run.call(input=prompt, tools=tools)
    for _ in range(max_turns):
        fcs = [s for s in r.steps or [] if s.type == "function_call"]
        if not fcs:
            return r.output_text or "", [s for s in run.log]
        results = [{"type": "function_result", "name": f.name, "call_id": f.id,
                    "result": handler(f.name, to_dict(f.arguments) or {})} for f in fcs]
        r = run.call(input=results, tools=tools, previous_interaction_id=r.id)
    return r.output_text or "", run.log


def arm(name, c, model, up):
    run = Run(c, model)
    pdf, xlsx = up["pdf"], up["xlsx"]
    extra = {}
    if name == "pdf_whole":
        text = run.call(input=[pdf_block(pdf), {"type": "text", "text": Q_PDF}]).output_text
        want = ANS["pdf"]["q3_shipments"]
    elif name == "pdf_text_only":
        text = run.call(input=[pdf_block(pdf, layers=["page_text"]), {"type": "text", "text": Q_PDF}]).output_text
        want = ANS["pdf"]["q3_shipments"]
    elif name == "pdf_skim_zoom":
        skim = run.call(input=[pdf_block(pdf, layers=["page_text"]),
                               {"type": "text", "text": "Which page of this report has the chart or figure showing "
                                "Atlas robot shipments by quarter? Reply with the page number only."}]).output_text
        m = re.search(r"\d+", skim or "")
        page = int(m.group()) if m else 1
        extra["page_found"] = page
        text = run.call(input=[pdf_block(pdf, page, page, ["page_image"], "high"),
                               {"type": "text", "text": Q_PDF}]).output_text
        want = ANS["pdf"]["q3_shipments"]
    elif name == "pdf_toc_zoom":
        skim = run.call(input=[pdf_block(pdf, 1, 3, ["page_text"]),
                               {"type": "text", "text": "These are the first pages of a report. Which page has the "
                                "chart or figure showing Atlas robot shipments by quarter? Reply with the page number "
                                "only."}]).output_text
        m = re.search(r"\d+", skim or "")
        page = int(m.group()) if m else 1
        extra["page_found"] = page
        text = run.call(input=[pdf_block(pdf, page, page, ["page_image"], "high"),
                               {"type": "text", "text": Q_PDF}]).output_text
        want = ANS["pdf"]["q3_shipments"]
    elif name == "pdf_agent":
        tools = [{"type": "function", "name": "read_report_pages",
                  "description": "Load pages of the Northwind FY2026 annual report (160 pages). Use layer "
                                 "'page_text' to skim text cheaply, or 'page_image' to see charts and layout.",
                  "parameters": {"type": "object", "properties": {
                      "start_page": {"type": "integer", "description": "1-indexed first page."},
                      "end_page": {"type": "integer", "description": "1-indexed last page, inclusive."},
                      "layer": {"type": "string", "enum": ["page_text", "page_image"]}},
                      "required": ["start_page", "end_page", "layer"]}}]
        pages = []

        def h(_, a):
            pages.append(f"{a.get('start_page')}-{a.get('end_page')}:{a.get('layer')}")
            res = "high" if a.get("layer") == "page_image" else None
            return [pdf_block(pdf, a.get("start_page"), a.get("end_page"), [a.get("layer", "page_text")], res)]
        text, _ = agent_loop(run, Q_PDF, tools, h)
        extra["pages_loaded"] = ";".join(pages)
        want = ANS["pdf"]["q3_shipments"]
    elif name == "xlsx_whole":
        text = run.call(input=[xlsx_block(xlsx), {"type": "text", "text": Q_EMEA}]).output_text
        want = ANS["xlsx"]["emea_q3_revenue_k"]
    elif name == "xlsx_slice":
        text = run.call(input=[xlsx_block(xlsx, 2, "A1:F6"), {"type": "text", "text": Q_EMEA}]).output_text
        want = ANS["xlsx"]["emea_q3_revenue_k"]
    elif name == "trap_tab1_data":
        text = run.call(input=[xlsx_block(xlsx, 1, None, ["data"]), {"type": "text", "text": Q_TRAP}]).output_text
        want = ANS["xlsx"]["ebitda_ex_adjustment_k"]
    elif name == "trap_tab1_formulas":
        text = run.call(input=[xlsx_block(xlsx, 1, None, ["data", "formulas"]),
                               {"type": "text", "text": Q_TRAP}]).output_text
        want = ANS["xlsx"]["ebitda_ex_adjustment_k"]
    elif name == "trap_whole":
        text = run.call(input=[xlsx_block(xlsx), {"type": "text", "text": Q_TRAP}]).output_text
        want = ANS["xlsx"]["ebitda_ex_adjustment_k"]
    elif name == "trap_agent":
        tools = [{"type": "function", "name": "read_workbook",
                  "description": "Load part of the Northwind FY2026 model workbook. Tabs: 1 Summary, 2 Revenue by "
                                 "Region, 3 Operating Detail, 4 Assumptions, 5 Transactions (8,000 rows). "
                                 "Layers: 'data' (values), 'formulas' (raw formulas).",
                  "parameters": {"type": "object", "properties": {
                      "sheet_index": {"type": "integer", "description": "1-indexed tab."},
                      "cells": {"type": "string", "description": "Optional A1 range, for example 'A1:F20'."},
                      "layers": {"type": "array", "items": {"type": "string", "enum": ["data", "formulas"]}}},
                      "required": ["sheet_index", "layers"]}}]
        reads = []

        def h(_, a):
            reads.append(f"{a.get('sheet_index')}!{a.get('cells', 'all')}:{'+'.join(a.get('layers', []))}")
            return [xlsx_block(xlsx, a.get("sheet_index"), a.get("cells"), a.get("layers"))]
        text, _ = agent_loop(run, Q_TRAP, tools, h)
        extra["reads"] = ";".join(reads)
        want = ANS["xlsx"]["ebitda_ex_adjustment_k"]
    else:
        raise ValueError(name)
    correct = has_num(text, want)
    refused = bool(re.search(r"cannot|can't|unable|not possible|missing|not provided|not available|insufficient",
                             text or "", re.I))
    confident_wrong = not correct and not refused
    return run, text or "", {"correct": correct, "refused": refused and not correct,
                             "confident_wrong": confident_wrong, **extra}


ARMS = ["pdf_whole", "pdf_text_only", "pdf_skim_zoom", "pdf_toc_zoom", "pdf_agent", "xlsx_whole", "xlsx_slice",
        "trap_tab1_data", "trap_tab1_formulas", "trap_agent", "trap_whole"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemini-4-hydrogen")
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--tag", default=time.strftime("%Y%m%d_%H%M"))
    a = ap.parse_args()
    c = client()
    up = upload(c)
    out = ROOT / "runs" / f"files_{a.tag}"
    jobs = [(n, i) for n in a.arms.split(",") for i in range(a.runs)]
    rows = []

    def work(j):
        name, rep = j
        t0 = time.perf_counter()
        for attempt in range(3):
            try:
                run, text, res = arm(name, c, a.model, up)
                break
            except Exception as e:
                err = str(e)[:400]
                time.sleep(5 * (attempt + 1))
        else:
            return {"arm": name, "rep": rep, "error": err}
        wall = time.perf_counter() - t0
        save_json(out / f"{name}_{rep}.json", {"text": text, "turns": run.turns, "log": run.log, **res})
        return {"model": a.model, "arm": name, "rep": rep, "calls": len(run.turns), "wall_s": round(wall, 2),
                **res, **run.total, "cost_usd": round(cost(a.model, run.total), 6), "answer": text[:160]}

    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(work, j) for j in jobs]
        for i, f in enumerate(as_completed(futs), 1):
            row = f.result()
            rows.append(row)
            print(f"[{i}/{len(jobs)}] {row['arm']:<20} in={row.get('input', '-'):>8} "
                  f"ok={row.get('correct', row.get('error'))} ${row.get('cost_usd', '')} "
                  f"{row.get('answer', '')[:70]!r}", flush=True)
            fields = sorted({k for r in rows for k in r}, key=lambda k: (k not in row, k))
            with open(ROOT / "runs" / f"files_{a.tag}.csv", "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=fields)
                w.writeheader()
                w.writerows(rows)


if __name__ == "__main__":
    main()
