"""Task 16 (PQ-16) - Monthly management report pack, for any month, with one command.

    python build_report.py                    # the latest complete month (the data cut-off month)
    python build_report.py --month 2026-03    # any month from Apr 2025 to the cut-off
    python build_report.py --list             # show which months can be built

Makes two files in reports/ (not committed to Git):
    PulseIQ_Monthly_Pack_YYYY-MM.pdf     for leaders: 5 sections, each a chart and/or a table
    PulseIQ_Monthly_Pack_YYYY-MM.xlsx    the same 5 tables, for finance to work with

The 5 sections (each one reads a governed metric view, the same ones the dashboard uses):
    1 Company scorecard            metrics.t15_scorecard                         (Task 15)
    2 Headcount and attrition      metrics.m01_headcount_company, m02_m03_hires_exits_company,
                                   m05_attrition_rate_rolling_12m_company       (Tasks 4, 7)
    3 Payroll cost vs budget       metrics.t10_budget_vs_actual(_company)        (Tasks 9, 10)
    4 Profit and loss              metrics.t11_pnl_month                         (Task 11)
    5 Cash and receivables         metrics.t12_cash_month, metrics.m20_dso       (Task 12)
Every page is stamped with the report period, the trend window and the data cut-off (metrics.t16_report_stamp).

Rules kept from the dashboard: only metrics.* and dq.* are read, the database is opened read-only, and groups
under the minimum size stay hidden (they are inside the company totals). Run python run_pipeline.py first.
"""
import argparse
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb
import matplotlib
import pandas as pd

matplotlib.use("Agg")                     # draw to files, no screen needed (works on a server / GitHub Actions)
import matplotlib.pyplot as plt          # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402
from openpyxl import load_workbook  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_LEFT  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,  # noqa: E402
                                Table, TableStyle)

from dashboard.style import BLUE, GREY, ORANGE, STATUS, fmt_inr  # noqa: E402
from pipeline.config import DB_PATH, REPORTS_DIR, ROOT  # noqa: E402

ALLOWED_SCHEMAS = {"metrics", "dq"}
TREND_MONTHS = 12

# ₹ is not in the PDF base fonts, so use DejaVu Sans, which ships inside matplotlib on every computer
FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": GREY, "axes.titlesize": 10})


# ------------------------------------------------------------------------------------------ data
def query(con, sql: str, params: tuple = ()) -> pd.DataFrame:
    """Same rule as dashboard/db.py: the report may only read governed metric views and the quality report."""
    schemas = set(re.findall(r"\b(?:from|join)\s+([a-z_]+)\.", sql, flags=re.I))
    if not schemas or not schemas <= ALLOWED_SCHEMAS:
        raise ValueError(f"The report may only read metric views; this query reads {schemas or 'nothing'}")
    return con.execute(sql, list(params)).df()


def month_label(d) -> str:
    return pd.Timestamp(d).strftime("%b %Y")


def day_label(d) -> str:
    return pd.Timestamp(d).strftime("%d %b %Y").lstrip("0")


def git_version() -> str:
    try:
        out = subprocess.run(["git", "describe", "--tags", "--always", "--dirty"], cwd=ROOT,
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or "not a git checkout"
    except (OSError, subprocess.SubprocessError):
        return "not a git checkout"


def load(con, month: date) -> dict:
    m = pd.Timestamp(month)
    start = (m - pd.DateOffset(months=TREND_MONTHS - 1)).date()
    d = {"month": m.date(), "start": start}
    d["stamp"] = query(con, "SELECT * FROM metrics.t16_report_stamp").iloc[0]
    d["feeds"] = query(con, "SELECT feed, source_table, last_date, sets_cutoff FROM metrics.t16_feed_freshness ORDER BY sort_order")

    d["scorecard"] = query(con, """SELECT kpi_order, kpi, metric_id, unit, value, target, previous_value, status, trend, source_view
                                   FROM metrics.t15_scorecard WHERE month = ? ORDER BY kpi_order""", (month,))
    d["people"] = query(con, """
        SELECT h.month, h.headcount, x.hires, x.exits, x.voluntary_exits, r.attrition_rate_12m_pct
        FROM metrics.m01_headcount_company h
        LEFT JOIN metrics.m02_m03_hires_exits_company x USING (month)
        LEFT JOIN metrics.m05_attrition_rate_rolling_12m_company r USING (month)
        WHERE h.month BETWEEN ? AND ? ORDER BY h.month""", (start, month))
    d["dept_people"] = query(con, """
        SELECT department_name, headcount_end, hires, exits, attrition_rate_pct, overtime_share_pct, leave_days_per_head
        FROM metrics.t13_dept_month WHERE month = ? ORDER BY headcount_end DESC""", (month,))
    d["budget"] = query(con, """SELECT department_name, budget, actual, variance, variance_pct, status, employees_paid
                                FROM metrics.t10_budget_vs_actual WHERE month = ?
                                ORDER BY variance DESC NULLS FIRST""", (month,))
    d["budget_company"] = query(con, "SELECT * FROM metrics.t10_budget_vs_actual_company WHERE month BETWEEN ? AND ? ORDER BY month",
                                (start, month))
    d["pnl"] = query(con, """SELECT month, revenue, other_income, payroll_expense, operating_expenses, depreciation_and_bank,
                                    total_expense, net_profit, margin_pct, payroll_pct_of_revenue
                             FROM metrics.t11_pnl_month WHERE month BETWEEN ? AND ? ORDER BY month""", (start, month))
    d["cash"] = query(con, """SELECT c.month, c.cash_in, c.cash_out, c.net_cash, c.closing_bank, s.closing_receivables, s.dso_days
                              FROM metrics.t12_cash_month c LEFT JOIN metrics.m20_dso s USING (month)
                              WHERE c.month BETWEEN ? AND ? ORDER BY c.month""", (start, month))
    d["window_start"] = min(df.month.min() for df in (d["people"], d["pnl"], d["cash"], d["budget_company"]) if len(df))
    return d


# ------------------------------------------------------------------------------------------ formatting
def money(v) -> str:
    """fmt_inr from the dashboard, with the minus sign in front of the ₹: −₹22.82 L, not ₹-22.82 L."""
    if v is None or pd.isna(v):
        return "–"
    return ("−" if v < 0 else "") + fmt_inr(abs(v))


def show(v, unit) -> str:
    if v is None or pd.isna(v):
        return "–"
    return {"inr": money(v), "pct": f"{v:.2f}%", "days": f"{v:.1f} days"}[unit]


def dot(status) -> str:
    """A coloured dot AND the word: the PDF font has no emoji, and colour is never shown alone."""
    st = status_word(status)
    return f"<font color='{STATUS.get(st, STATUS['No target'])[0]}'>●</font> {st}"


def inr_axis(v, _pos=None) -> str:
    a = abs(v)
    return f"₹{v / 1e7:.1f} Cr" if a >= 1e7 else (f"₹{v / 1e5:.0f} L" if a >= 1e5 else f"₹{v:,.0f}")


def n(v) -> str:
    """Whole number, or a dash when the value is missing (e.g. no exits recorded for that department)."""
    return "–" if v is None or pd.isna(v) else f"{int(v):,}"


def status_word(s) -> str:
    return "No target" if s is None or pd.isna(s) else str(s)


# ------------------------------------------------------------------------------------------ charts
def save(fig, path: Path) -> Path:
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def chart_people(d, path):
    p = d["people"]
    fig, ax = plt.subplots(figsize=(7.2, 2.7))
    x = p.month.dt.strftime("%b %y")
    ax.bar(x, p.hires, color=BLUE, alpha=0.35, label="Hires")
    ax.bar(x, -p.exits, color=ORANGE, label="Exits (shown below zero)")
    ax.set_ylabel("People joining / leaving")
    ax.axhline(0, color=GREY, lw=0.6)
    ax2 = ax.twinx()
    ax2.plot(x, p.headcount, color=BLUE, lw=2, marker="o", ms=3, label="Headcount (month end)")
    ax2.set_ylabel("Headcount")
    ax2.spines["top"].set_visible(False)
    for lbl, val in [(x.iloc[-1], p.headcount.iloc[-1])]:
        ax2.annotate(f"{int(val)}", (lbl, val), textcoords="offset points", xytext=(0, 6), ha="center", color=BLUE, fontsize=8)
    ax.tick_params(axis="x", labelsize=7, rotation=0)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h2 + h1, l2 + l1, loc="upper left", fontsize=7, frameon=False, ncol=3)
    ax2.set_ylim(min(p.headcount) * 0.9, max(p.headcount) * 1.08)
    return save(fig, path)


def chart_budget(d, path):
    b = d["budget"].sort_values("variance_pct", na_position="first")
    fig, ax = plt.subplots(figsize=(7.2, 0.28 * len(b) + 0.9))
    vals = b.variance_pct.fillna(0)
    cols = [STATUS.get(s, STATUS["No target"])[0] for s in b.status]
    ax.barh(b.department_name, vals, color=cols)
    for i, (v, s) in enumerate(zip(b.variance_pct, b.status)):
        txt = "no budget yet" if pd.isna(v) else f"{v:+.1f}%  {s}"
        ax.annotate(txt, (0 if pd.isna(v) else v, i), textcoords="offset points",
                    xytext=(4 if pd.isna(v) or v >= 0 else -4, 0), ha="left" if pd.isna(v) or v >= 0 else "right",
                    va="center", fontsize=7)
    ax.axvline(0, color=GREY, lw=0.8)
    ax.set_xlabel("Variance vs budget, %   (+ = overspend)")
    ax.tick_params(axis="y", labelsize=7.5)
    lim = max(5.0, float(vals.abs().max()) * 1.6)
    ax.set_xlim(-lim, lim)
    return save(fig, path)


def chart_pnl(d, path):
    p = d["pnl"]
    fig, ax = plt.subplots(figsize=(7.2, 2.7))
    x = p.month.dt.strftime("%b %y")
    ax.plot(x, p.revenue, color=BLUE, lw=2, marker="o", ms=3, label="Revenue")
    ax.plot(x, p.total_expense, color=GREY, lw=1.6, marker="o", ms=3, label="Total expense")
    ax.bar(x, p.net_profit, color=[BLUE if v >= 0 else ORANGE for v in p.net_profit], alpha=0.35, label="Net profit")
    ax.yaxis.set_major_formatter(FuncFormatter(inr_axis))
    ax.tick_params(axis="x", labelsize=7)
    ax.legend(loc="upper left", fontsize=7, frameon=False, ncol=3)
    return save(fig, path)


def chart_cash(d, path):
    c = d["cash"]
    fig, ax = plt.subplots(figsize=(7.2, 2.7))
    x = c.month.dt.strftime("%b %y")
    ax.bar(x, c.net_cash, color=[BLUE if v >= 0 else ORANGE for v in c.net_cash], alpha=0.45, label="Net cash flow")
    ax.plot(x, c.closing_bank, color=BLUE, lw=2, marker="o", ms=3, label="Closing bank balance")
    ax.yaxis.set_major_formatter(FuncFormatter(inr_axis))
    ax.axhline(0, color=GREY, lw=0.6)
    ax.tick_params(axis="x", labelsize=7)
    ax2 = ax.twinx()
    ax2.plot(x, c.dso_days, color=GREY, lw=1.4, ls="--", marker="s", ms=2.5, label="DSO (days, right axis)")
    ax2.set_ylabel("Days")
    ax2.spines["top"].set_visible(False)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=7, frameon=False, ncol=3)
    return save(fig, path)


# ------------------------------------------------------------------------------------------ PDF
BODY = ParagraphStyle("body", fontName="DejaVu", fontSize=8.5, leading=11.5, alignment=TA_LEFT)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7, leading=9, textColor=colors.HexColor("#555555"))
H1 = ParagraphStyle("h1", parent=BODY, fontName="DejaVu-Bold", fontSize=17, leading=21, spaceAfter=2)
H2 = ParagraphStyle("h2", parent=BODY, fontName="DejaVu-Bold", fontSize=12, leading=15, spaceBefore=4, spaceAfter=4,
                    textColor=colors.HexColor(BLUE))
CELL = ParagraphStyle("cell", parent=BODY, fontSize=7.5, leading=9.5)


def table(rows, widths, header=True, align_right_from=1, zebra=True):
    rows = [[c if isinstance(c, Paragraph) else Paragraph(str(c), CELL) for c in r] for r in rows]
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [("FONTNAME", (0, 0), (-1, -1), "DejaVu"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(GREY)),
             ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef4fc")))
    if zebra:
        for i in range(2 if header else 1, len(rows), 2):
            style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f7f7f5")))
    t.setStyle(TableStyle(style))
    return t


def bold(text):
    return Paragraph(f"<b>{text}</b>", ParagraphStyle("b", parent=CELL, fontName="DejaVu-Bold"))


def build_pdf(d, path: Path, charts: dict):
    s = d["stamp"]
    title_month = month_label(d["month"])
    period = f"{day_label(d['month'])} – {day_label(pd.Timestamp(d['month']) + pd.offsets.MonthEnd(0))}"
    window = f"{month_label(d['window_start'])} – {title_month}"
    stamp_line = (f"PulseIQ monthly pack · {title_month} · period {period} · data cut-off {day_label(s.cutoff_date)}")

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("DejaVu", 7)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(15 * mm, 9 * mm, stamp_line)
        canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {doc.page}")
        canvas.drawString(15 * mm, A4[1] - 9 * mm, "Zenith Nova Technologies · fictional training data · aggregates only")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                            bottomMargin=15 * mm, title=f"PulseIQ Monthly Pack {title_month}", author="PulseIQ")
    W = A4[0] - 30 * mm
    story = [Paragraph(f"PulseIQ monthly management pack — {title_month}", H1),
             Paragraph("Zenith Nova Technologies · people, payroll, finance and cash, from the governed metric layer", SMALL),
             Spacer(1, 5)]

    # stamp box: the five facts that make the numbers trustworthy
    handled = int(s.checks_run) - int(s.checks_passed) - int(s.blocking_failures)
    dq_text = (f"{int(s.checks_run)} checks: {int(s.checks_passed)} clean, {handled} found issues that were handled "
               f"(bad rows left out or owner alerted), {int(s.blocking_failures)} blocking. "
               f"{int(s.rows_quarantined)} of {int(s.rows_loaded):,} rows failed a contract and were quarantined.")
    stamp = [[bold("Report period"), period, bold("Data cut-off"), day_label(s.cutoff_date)],
             [bold("Trend window"), f"{window} (up to {TREND_MONTHS} months)", bold("Data loaded"),
              f"{pd.Timestamp(s.loaded_at):%d %b %Y %H:%M} UTC"],
             [bold("Data quality"), Paragraph(dq_text, CELL), bold("Generated"),
              f"{datetime.now(timezone.utc):%d %b %Y %H:%M} UTC · {git_version()}"]]
    t = table(stamp, [24 * mm, 74 * mm, 24 * mm, W - 122 * mm], header=False, zebra=False)
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor(BLUE)),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f5f9fe"))]))
    story += [t, Spacer(1, 4),
              Paragraph(f"The cut-off is the last day for which every monthly feed (payroll, headcount, attendance, closed "
                        f"ledger periods) has data. Nothing after {day_label(s.cutoff_date)} is in this pack. Months that "
                        f"can be reported: {month_label(s.first_report_month)} to {month_label(s.last_report_month)}.", SMALL)]

    # 1 scorecard
    sc = d["scorecard"]
    g, a, r = (int((sc.status == x).sum()) for x in ("Green", "Amber", "Red"))
    story += [Paragraph("1  Company scorecard", H2),
              Paragraph(f"{g} green, {a} amber, {r} red; {int((sc.status == 'No target').sum())} KPIs have no official target, "
                        f"so they get no colour. Trend compares with the month before.", BODY), Spacer(1, 3)]
    rows = [["KPI", "Value", "Target", "Status", "Last month", "Trend", "Source"]]
    for _, k in sc.iterrows():
        rows.append([k.kpi, show(k.value, k.unit), show(k.target, k.unit), dot(k.status),
                     show(k.previous_value, k.unit), k.trend, Paragraph(f"{k.metric_id} · {k.source_view.replace('metrics.', '')}", SMALL)])
    story.append(table(rows, [36 * mm, 19 * mm, 18 * mm, 23 * mm, 19 * mm, 17 * mm, W - 132 * mm]))
    story.append(Paragraph("Status is always a word, never colour alone. Targets: kpi_targets and the payroll budget. "
                           "Source = metric id and the metric view the number is read from.", SMALL))

    # 2 people
    p = d["people"].iloc[-1]
    story += [PageBreak(), Paragraph("2  Headcount and attrition", H2),
              Paragraph(f"Headcount at month end: <b>{n(p.headcount)}</b> ({n(p.hires)} hires, {n(p.exits)} exits, "
                        f"{n(p.voluntary_exits)} voluntary). Rolling 12-month attrition: <b>{show(p.attrition_rate_12m_pct, 'pct')}</b>.",
                        BODY),
              Image(str(charts["people"]), width=W, height=W * 2.7 / 7.2)]
    rows = [["Department", "Headcount", "Hires", "Exits", "Attrition %", "Overtime share", "Leave days / head"]]
    for _, x in d["dept_people"].iterrows():
        rows.append([x.department_name, n(x.headcount_end), n(x.hires), n(x.exits), show(x.attrition_rate_pct, "pct"),
                     show(x.overtime_share_pct, "pct"), f"{x.leave_days_per_head:.2f}" if pd.notna(x.leave_days_per_head) else "–"])
    story += [Spacer(1, 3), Paragraph(f"By department, {month_label(d['month'])} (metrics.t13_dept_month)", BODY), Spacer(1, 2),
              table(rows, [48 * mm, 20 * mm, 16 * mm, 16 * mm, 24 * mm, 26 * mm, W - 150 * mm]),
              Paragraph("Departments under the minimum group size are hidden; their people are inside the company total.", SMALL)]

    # 3 payroll vs budget
    bc = d["budget_company"].iloc[-1]
    story += [PageBreak(), Paragraph("3  Payroll cost vs budget", H2),
              Paragraph(f"Company payroll (employer cost) <b>{money(bc.actual)}</b> against a budget of {money(bc.budget)}: "
                        f"variance <b>{'+' if bc.variance > 0 else '−'}{money(abs(bc.variance))}</b> ({bc.variance_pct:+.2f}%), "
                        f"status {dot(bc.status)}. Positive = overspend.", BODY),
              Image(str(charts["budget"]), width=W, height=W * (0.28 * len(d["budget"]) + 0.9) / 7.2)]
    rows = [["Department", "Budget", "Actual", "Variance (+ = over)", "Variance %", "Status", "People paid"]]
    for _, x in d["budget"].iterrows():
        nb = pd.isna(x.budget)
        rows.append([x.department_name, "no budget" if nb else money(x.budget), money(x.actual),
                     "–" if nb else f"{'+' if x.variance > 0 else '−'}{money(abs(x.variance))}",
                     "–" if nb else f"{x.variance_pct:+.2f}%", dot(x.status), n(x.employees_paid)])
    story += [Spacer(1, 3), table(rows, [44 * mm, 25 * mm, 25 * mm, 30 * mm, 20 * mm, 20 * mm, W - 164 * mm]),
              Paragraph("Amber = over budget by up to 2%, Red = more than 2% (Task 10 rule). 'No budget' = the department is "
                        "paid but has no budget line yet; its cost is still in the company total.", SMALL)]

    # 4 P&L
    pl = d["pnl"].iloc[-1]
    story += [PageBreak(), Paragraph("4  Profit and loss", H2),
              Paragraph(f"Revenue <b>{money(pl.revenue)}</b>, total expense {money(pl.total_expense)}, net profit "
                        f"<b>{money(pl.net_profit)}</b> (margin {pl.margin_pct:.1f}%). Payroll is {pl.payroll_pct_of_revenue:.1f}% "
                        f"of revenue.", BODY),
              Image(str(charts["pnl"]), width=W, height=W * 2.7 / 7.2)]
    rows = [["Month", "Revenue", "Other income", "Payroll", "Other operating", "Depr. & bank", "Net profit", "Margin"]]
    for _, x in d["pnl"].iterrows():
        rows.append([month_label(x.month), money(x.revenue), money(x.other_income), money(x.payroll_expense),
                     money(x.operating_expenses), money(x.depreciation_and_bank), money(x.net_profit), f"{x.margin_pct:.1f}%"])
    story += [Spacer(1, 3), table(rows, [20 * mm] + [(W - 36 * mm) / 6] * 6 + [16 * mm]),
              Paragraph("From the general ledger (metrics.t11_pnl_month); group accounts are never counted.", SMALL)]

    # 5 cash
    cm = d["cash"].iloc[-1]
    story += [PageBreak(), Paragraph("5  Cash and receivables", H2),
              Paragraph(f"Cash in {money(cm.cash_in)}, cash out {money(cm.cash_out)}, net <b>{money(cm.net_cash)}</b>. "
                        f"Closing bank balance <b>{money(cm.closing_bank)}</b>. Days sales outstanding: "
                        f"<b>{show(cm.dso_days, 'days')}</b>.", BODY),
              Image(str(charts["cash"]), width=W, height=W * 2.7 / 7.2)]
    rows = [["Month", "Cash in", "Cash out", "Net cash", "Closing bank", "Receivables", "DSO"]]
    for _, x in d["cash"].iterrows():
        rows.append([month_label(x.month), money(x.cash_in), money(x.cash_out), money(x.net_cash), money(x.closing_bank),
                     money(x.closing_receivables), show(x.dso_days, "days")])
    story += [Spacer(1, 3), table(rows, [20 * mm] + [(W - 42 * mm) / 5] * 5 + [22 * mm]),
              Paragraph("Cash from the bank lines of the ledger (metrics.t12_cash_month); DSO from metrics.m20_dso.", SMALL)]

    # notes
    feeds = [["Feed", "Source table", "Last date", "Sets the cut-off?"]] + [
        [f.feed, f.source_table, day_label(f.last_date), "yes" if f.sets_cutoff else "no (information only)"]
        for _, f in d["feeds"].iterrows()]
    story += [Spacer(1, 8), KeepTogether([Paragraph("About this pack", H2),
              Paragraph("Built by <font name='DejaVu-Bold'>python build_report.py --month "
                        f"{pd.Timestamp(d['month']):%Y-%m}</font> from the governed metric layer of the PulseIQ warehouse. "
                        "Every number has one definition in sql/metric_views.sql or a task view; the same views feed the "
                        "dashboard, so the pack and the dashboard cannot disagree.", BODY), Spacer(1, 3),
              table(feeds, [50 * mm, 55 * mm, 30 * mm, W - 135 * mm])])]
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)


# ------------------------------------------------------------------------------------------ Excel
def build_xlsx(d, path: Path):
    s = d["stamp"]
    about = pd.DataFrame([
        ("Report", f"PulseIQ monthly management pack - {month_label(d['month'])}"),
        ("Report period", f"{day_label(d['month'])} to {day_label(pd.Timestamp(d['month']) + pd.offsets.MonthEnd(0))}"),
        ("Trend window", f"{month_label(d['window_start'])} to {month_label(d['month'])}"),
        ("Data cut-off", day_label(s.cutoff_date)),
        ("Data loaded", f"{pd.Timestamp(s.loaded_at):%d %b %Y %H:%M} UTC (run {s.load_run_id})"),
        ("Data quality", f"{int(s.checks_passed)} of {int(s.checks_run)} checks passed, {int(s.blocking_failures)} blocking; "
                         f"{int(s.rows_quarantined)} rows quarantined"),
        ("Generated", f"{datetime.now(timezone.utc):%d %b %Y %H:%M} UTC · {git_version()}"),
        ("Privacy", "Aggregates only; groups under the minimum size hidden (inside the company totals)"),
        ("Data", "Zenith Nova Technologies - fictional training data"),
    ], columns=["Item", "Value"])
    sheets = {
        "0 About": about,
        "1 Scorecard": d["scorecard"].drop(columns=["kpi_order"]),
        "2 Headcount": d["people"].assign(month=d["people"].month.dt.date),
        "2b Departments": d["dept_people"],
        "3 Payroll vs budget": d["budget"],
        "3b Payroll trend": d["budget_company"].assign(month=d["budget_company"].month.dt.date),
        "4 Profit and loss": d["pnl"].assign(month=d["pnl"].month.dt.date),
        "5 Cash": d["cash"].assign(month=d["cash"].month.dt.date),
    }
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False, startrow=2)
    wb = load_workbook(path)
    stamp = f"Data cut-off {day_label(s.cutoff_date)} · period {month_label(d['month'])} · PulseIQ (fictional data)"
    head = PatternFill("solid", fgColor="EEF4FC")
    for ws in wb.worksheets:
        ws["A1"] = f"{ws.title[2:].strip()} — {month_label(d['month'])}"
        ws["A1"].font = Font(bold=True, size=13)
        ws["A2"] = stamp
        ws["A2"].font = Font(italic=True, size=9, color="555555")
        for c in ws[3]:
            c.font, c.fill, c.alignment = Font(bold=True), head, Alignment(wrap_text=True, vertical="center")
        for col in ws.iter_cols(min_row=3):
            name = str(col[0].value or "")
            width = max([len(name)] + [len(f"{v.value:,.2f}" if isinstance(v.value, float) else str(v.value or "")) for v in col[1:]])
            ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
            for c in col[1:]:
                if isinstance(c.value, float):
                    c.number_format = "0.00" if any(k in name for k in ("pct", "rate", "days", "share", "head")) else "#,##0"
        ws.freeze_panes = "A4"
    wb.save(path)


# ------------------------------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the PulseIQ monthly report pack (PDF + Excel).")
    ap.add_argument("--month", help="YYYY-MM. Default: the latest complete month (the data cut-off month).")
    ap.add_argument("--format", choices=["pdf", "xlsx", "both"], default="both")
    ap.add_argument("--out", type=Path, default=REPORTS_DIR, help="Folder for the files (default: reports/)")
    ap.add_argument("--list", action="store_true", help="List the months that can be built and stop.")
    args = ap.parse_args(argv)

    if not DB_PATH.exists():
        print(f"No database at {DB_PATH}. Build it first:  python run_pipeline.py")
        return 2
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        s = query(con, "SELECT * FROM metrics.t16_report_stamp").iloc[0]
    except duckdb.Error as e:
        print(f"The database has no report stamp view ({e.__class__.__name__}). Re-run:  python run_pipeline.py")
        return 2
    first, last = pd.Timestamp(s.first_report_month).date(), pd.Timestamp(s.last_report_month).date()
    if int(s.blocking_failures) > 0:
        print("A BLOCK-level quality check failed on the latest load. The pack is not built. See dq.v_dq_latest.")
        return 3
    if args.list:
        months = pd.date_range(first, last, freq="MS")
        print(f"Months that can be built ({len(months)}), data cut-off {day_label(s.cutoff_date)}:")
        print("  " + ", ".join(m.strftime("%Y-%m") for m in months))
        return 0

    if args.month:
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", args.month):
            print(f"--month must look like 2026-03, not '{args.month}'.")
            return 2
        month = date.fromisoformat(args.month + "-01")
    else:
        month = last
    if month > last:
        print(f"{month_label(month)} is after the data cut-off ({day_label(s.cutoff_date)}). "
              f"The latest month you can build is {last:%Y-%m}.")
        return 2
    if month < first:
        print(f"{month_label(month)} is before the finance data starts. The first month you can build is {first:%Y-%m}.")
        return 2

    d = load(con, month)
    con.close()
    args.out.mkdir(parents=True, exist_ok=True)
    base = args.out / f"PulseIQ_Monthly_Pack_{month:%Y-%m}"
    made = []
    if args.format in ("pdf", "both"):
        tmp = args.out / ".charts"
        tmp.mkdir(exist_ok=True)
        charts = {"people": chart_people(d, tmp / "people.png"), "budget": chart_budget(d, tmp / "budget.png"),
                  "pnl": chart_pnl(d, tmp / "pnl.png"), "cash": chart_cash(d, tmp / "cash.png")}
        build_pdf(d, base.with_suffix(".pdf"), charts)
        for f in charts.values():
            f.unlink()
        tmp.rmdir()
        made.append(base.with_suffix(".pdf"))
    if args.format in ("xlsx", "both"):
        build_xlsx(d, base.with_suffix(".xlsx"))
        made.append(base.with_suffix(".xlsx"))

    print(f"PulseIQ monthly pack for {month_label(month)}  (data cut-off {day_label(s.cutoff_date)}, "
          f"trend window {month_label(d['window_start'])} - {month_label(month)})")
    for f in made:
        print(f"  {f.relative_to(ROOT) if f.is_relative_to(ROOT) else f}   {f.stat().st_size / 1024:,.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
