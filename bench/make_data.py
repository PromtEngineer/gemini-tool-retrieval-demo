"""Build the synthetic test files: a 160-page annual report PDF and a 5-tab workbook.

The company (Northwind Robotics) is fictional. Every answer the benchmark checks
is written to data/answers.json so scoring is exact.
"""
import json
import random
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import xlsxwriter
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)
rng = random.Random(135)

PAGES = 160
CHART_PAGE = 117
SHIPMENTS = {"Q1": 3920, "Q2": 4385, "Q3": 4812, "Q4": 5276}  # only drawn in the chart image

SECTIONS = [
    "Letter to shareholders", "Business overview", "Market and competition",
    "Products: warehouse robots", "Products: fleet software", "Manufacturing",
    "Supply chain", "Research and development", "Risk factors", "Human capital",
    "Properties", "Legal proceedings", "Management's discussion and analysis",
    "Results of operations", "Liquidity and capital resources", "Segment information",
    "Critical accounting estimates", "Controls and procedures", "Notes to financial statements",
]
SUBJECTS = ["Our fleet software", "The Atlas picker line", "Regional demand", "Our contract manufacturers",
            "Operating expenses", "Customer retention", "The service business", "Gross margin",
            "Deferred revenue", "Our installed base", "Warranty reserves", "Inventory levels"]
VERBS = ["increased", "declined", "held steady", "improved", "shifted", "grew"]
REASONS = ["as customers expanded pilot sites", "because of component lead times",
           "after the mid-year price change", "as larger fulfillment centers came online",
           "because of currency movements", "as we consolidated two suppliers",
           "after the move to subscription pricing", "despite slower orders in the first half"]


def sentence():
    return (f"{rng.choice(SUBJECTS)} {rng.choice(VERBS)} {rng.randint(2, 19)} percent "
            f"in fiscal 2026 {rng.choice(REASONS)}.")


def paragraph(n=5):
    return " ".join(sentence() for _ in range(n))


FIGURES = {  # figure number -> (page, title)
    1: (9, "Revenue by quarter, fiscal 2022-2026"), 2: (14, "Installed base by region"),
    3: (22, "Customer count by industry"), 4: (31, "Gross margin trend"),
    5: (38, "R&D spending as a share of revenue"), 6: (47, "Supplier concentration"),
    7: (56, "Headcount by function"), 8: (64, "Service attach rate"),
    9: (78, "Subscription revenue mix"), 10: (91, "Warranty claims per 1,000 units"),
    11: (104, "Operating expenses by category"), 12: (117, "Atlas warehouse robots shipped by quarter, fiscal 2026"),
    13: (129, "Free cash flow"), 14: (142, "Inventory days on hand"),
}


def other_chart(num, title):
    fig, ax = plt.subplots(figsize=(6.5, 3.6), dpi=200)
    labels = ["Q1", "Q2", "Q3", "Q4"] if num % 2 else ["FY22", "FY23", "FY24", "FY25", "FY26"]
    vals = [rng.randint(200, 9000) for _ in labels]
    if num % 3 == 0:
        ax.plot(labels, vals, marker="o", color="#a5674a")
    else:
        ax.bar(labels, vals, color="#6a8f5a")
    for x, v in zip(labels, vals):
        ax.annotate(f"{v:,}", (x, v), textcoords="offset points", xytext=(0, 5), ha="center", fontsize=10)
    ax.set_title(title, fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    path = DATA / f"fig{num}.png"
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def chart_png():
    fig, ax = plt.subplots(figsize=(6.5, 3.6), dpi=200)
    q = list(SHIPMENTS)
    v = list(SHIPMENTS.values())
    bars = ax.bar(q, v, color="#4a6fa5")
    for b, val in zip(bars, v):
        ax.text(b.get_x() + b.get_width() / 2, val + 60, f"{val:,}", ha="center", fontsize=11)
    ax.set_ylim(0, 6000)
    ax.set_ylabel("Units")
    ax.set_title("Atlas robots shipped, FY2026")
    ax.spines[["top", "right"]].set_visible(False)
    path = DATA / "fig12.png"
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def wrap(c, text, x, y, width=6.5 * inch, size=10, leading=14):
    c.setFont("Helvetica", size)
    line = ""
    for w in text.split():
        trial = (line + " " + w).strip()
        if c.stringWidth(trial, "Helvetica", size) > width:
            c.drawString(x, y, line)
            y -= leading
            line = w
        else:
            line = trial
    if line:
        c.drawString(x, y, line)
        y -= leading
    return y


def make_pdf():
    png = chart_png()
    path = DATA / "northwind_annual_report_fy2026.pdf"
    c = canvas.Canvas(str(path), pagesize=letter)
    per = (PAGES - 2) // len(SECTIONS)  # sections start on page 3
    for p in range(1, PAGES + 1):
        section = "Contents" if p <= 2 else SECTIONS[min((p - 3) // per, len(SECTIONS) - 1)]
        c.setFont("Helvetica", 8)
        c.drawString(inch, 0.6 * inch, f"Northwind Robotics, Inc. | Annual Report FY2026 | Page {p}")
        y = 10.2 * inch
        if p == 1:
            c.setFont("Helvetica-Bold", 22)
            c.drawString(inch, y, "Northwind Robotics, Inc.")
            c.setFont("Helvetica", 14)
            c.drawString(inch, y - 28, "Annual Report, Fiscal Year 2026 (fictional company)")
            y -= 70
        c.setFont("Helvetica-Bold", 13)
        c.drawString(inch, y, section)
        y -= 24
        fig_on_page = {pg: (n, t) for n, (pg, t) in FIGURES.items()}
        if p == 2:
            c.setFont("Helvetica-Bold", 13)
            c.drawString(inch, y, "Contents")
            y -= 20
            c.setFont("Helvetica", 10)
            for i, sec in enumerate(SECTIONS):
                c.drawString(inch, y, sec)
                c.drawRightString(7.5 * inch, y, str(3 + i * per))
                y -= 14
            y -= 14
            c.setFont("Helvetica-Bold", 13)
            c.drawString(inch, y, "List of figures")
            y -= 20
            c.setFont("Helvetica", 10)
            for n, (pg, t) in FIGURES.items():
                c.drawString(inch, y, f"Figure {n}: {t}")
                c.drawRightString(7.5 * inch, y, str(pg))
                y -= 14
        elif p in fig_on_page and p != CHART_PAGE:
            n, t = fig_on_page[p]
            png_n = other_chart(n, t)
            y = wrap(c, paragraph(2), inch, y)
            c.drawImage(ImageReader(str(png_n)), inch, y - 3.9 * inch, width=6.5 * inch, height=3.6 * inch)
            y -= 4.1 * inch
            c.setFont("Helvetica-Oblique", 9)
            c.drawString(inch, y, f"Figure {n}: {t}.")
            y -= 24
            y = wrap(c, paragraph(3), inch, y)
        elif p == CHART_PAGE:
            y = wrap(c, "Atlas shipments rose each quarter as two new fulfillment customers moved "
                        "from pilot to full deployment. Figure 12 shows quarterly unit shipments.", inch, y)
            c.drawImage(ImageReader(str(png)), inch, y - 3.9 * inch, width=6.5 * inch, height=3.6 * inch)
            y -= 4.1 * inch
            c.setFont("Helvetica-Oblique", 9)
            c.drawString(inch, y, "Figure 12: Atlas warehouse robots shipped by quarter, fiscal 2026.")
            y -= 24
            y = wrap(c, paragraph(3), inch, y)
        else:
            while y > 1.6 * inch:
                y = wrap(c, paragraph(rng.randint(3, 6)), inch, y) - 10
        c.showPage()
    c.save()
    return path


def make_xlsx():
    path = DATA / "northwind_model_fy2026.xlsx"
    wb = xlsxwriter.Workbook(str(path))
    bold = wb.add_format({"bold": True})
    money = wb.add_format({"num_format": "#,##0"})
    qs = ["Q1", "Q2", "Q3", "Q4"]

    # Tab 2: revenue by region (thousands of USD)
    regions = {"North America": [18200, 19050, 20410, 21980], "EMEA": [9480, 10120, 10865, 11530],
               "APAC": [6150, 6720, 7385, 8010], "LATAM": [1840, 1975, 2110, 2290]}
    # Tab 3: operating detail
    cogs = [17900, 18800, 19950, 21150]
    opex = [12100, 12450, 12900, 13300]
    override = 2400  # Tab 4, B14: management adjustment added to reported EBITDA (FY total)

    rev_q = [sum(r[i] for r in regions.values()) for i in range(4)]

    s1 = wb.add_worksheet("Summary")
    s2 = wb.add_worksheet("Revenue by Region")
    s3 = wb.add_worksheet("Operating Detail")
    s4 = wb.add_worksheet("Assumptions")
    s5 = wb.add_worksheet("Transactions")

    # Revenue by Region
    s2.write_row(0, 0, ["Region (USD thousands)"] + qs + ["FY2026"], bold)
    for i, (name, vals) in enumerate(regions.items(), start=1):
        s2.write(i, 0, name)
        s2.write_row(i, 1, vals, money)
        s2.write_formula(i, 5, f"=SUM(B{i+1}:E{i+1})", money, sum(vals))
    s2.write(5, 0, "Total", bold)
    for j in range(4):
        col = "BCDE"[j]
        s2.write_formula(5, j + 1, f"=SUM({col}2:{col}5)", money, rev_q[j])
    s2.write_formula(5, 5, "=SUM(F2:F5)", money, sum(rev_q))

    # Operating Detail
    s3.write_row(0, 0, ["Line (USD thousands)"] + qs + ["FY2026"], bold)
    for i, (name, vals) in enumerate([("Cost of revenue", cogs), ("Operating expenses", opex)], start=1):
        s3.write(i, 0, name)
        s3.write_row(i, 1, vals, money)
        s3.write_formula(i, 5, f"=SUM(B{i+1}:E{i+1})", money, sum(vals))

    # Assumptions: many rows; the override sits in B14
    s4.write_row(0, 0, ["Assumption", "Value", "Note"], bold)
    rows = [("FX rate EUR/USD", 1.08, "Planning rate"), ("Warranty reserve %", 0.021, ""),
            ("Bad debt %", 0.006, ""), ("Headcount growth %", 0.07, ""), ("Capex (USD k)", 9800, ""),
            ("Depreciation years", 5, ""), ("Tax rate", 0.21, ""), ("Price increase %", 0.03, "Mid-year"),
            ("Subscription mix %", 0.38, ""), ("Service attach %", 0.64, ""), ("Freight per unit (USD)", 410, ""),
            ("Inventory days", 74, "")]
    for i, (a, v, n) in enumerate(rows, start=1):
        s4.write_row(i, 0, [a, v, n])
    s4.write(13, 0, "Management adjustment to EBITDA (USD k)")
    s4.write(13, 1, override, money)  # B14
    s4.write(13, 2, "One-time add-back, approved by CFO. Included in reported EBITDA.")

    # Summary: reported EBITDA pulls the override from Assumptions!B14
    s1.write_row(0, 0, ["Northwind Robotics FY2026 (USD thousands)", "FY2026"], bold)
    s1.write(1, 0, "Revenue")
    s1.write_formula(1, 1, "='Revenue by Region'!F6", money, sum(rev_q))
    ebitda_ex = sum(rev_q) - sum(cogs) - sum(opex)
    ebitda_rep = ebitda_ex + override
    s1.write(2, 0, "EBITDA (reported)")
    s1.write_formula(2, 1, "=B2-'Operating Detail'!F2-'Operating Detail'!F3+Assumptions!B14", money, ebitda_rep)
    s1.write(3, 0, "EBITDA margin")
    s1.write_formula(3, 1, "=B3/B2", wb.add_format({"num_format": "0.0%"}), ebitda_rep / sum(rev_q))

    # Transactions: a big tab that makes the whole workbook expensive (8,000 rows x 6 cols)
    s5.write_row(0, 0, ["Date", "Order ID", "Customer", "Region", "Units", "Amount (USD)"], bold)
    custs = [f"Customer {i:03d}" for i in range(1, 241)]
    for r in range(1, 8001):
        m = rng.randint(1, 12)
        s5.write_row(r, 0, [f"2026-{m:02d}-{rng.randint(1, 28):02d}", f"NW-{100000 + r}",
                            rng.choice(custs), rng.choice(list(regions)), rng.randint(1, 12),
                            rng.randint(20, 900) * 100])
    wb.close()
    return path, {
        "emea_q3_revenue_k": regions["EMEA"][2],
        "ebitda_reported_k": ebitda_rep,
        "ebitda_ex_adjustment_k": ebitda_ex,
        "override_k": override,
    }


if __name__ == "__main__":
    pdf = make_pdf()
    xlsx, xans = make_xlsx()
    answers = {"pdf": {"file": pdf.name, "pages": PAGES, "chart_page": CHART_PAGE,
                       "q3_shipments": SHIPMENTS["Q3"]},
               "xlsx": {"file": xlsx.name, **xans}}
    (DATA / "answers.json").write_text(json.dumps(answers, indent=2))
    print(json.dumps(answers, indent=2))
