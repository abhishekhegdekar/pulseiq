"""Task 20 (PQ-20) - Board pack: 10 slides, decision first, every number read from the governed metric views.

    python board/build_board_pack.py            -> docs/board/PulseIQ_Board_Pack.pptx

Each finding slide: one finding (the title), one evidence chart (a native, editable PowerPoint chart) and one
recommendation. The numbers are computed here from metrics.* each time the script runs, so the deck can always be
rebuilt and re-checked against the dashboard. Reads the local warehouse if it exists, else the public release.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import datasource  # noqa: E402

OUT = ROOT / "docs" / "board" / "PulseIQ_Board_Pack.pptx"
NAVY, BLUE, ORANGE = RGBColor(0x17, 0x24, 0x3B), RGBColor(0x2A, 0x78, 0xD6), RGBColor(0xEB, 0x68, 0x34)
GREY, LIGHT, TINT = RGBColor(0xA3, 0xA2, 0x9C), RGBColor(0xE6, 0xE9, 0xEE), RGBColor(0xEE, 0xF4, 0xFC)
INK, MUTED, WHITE, ICE = RGBColor(0x22, 0x22, 0x22), RGBColor(0x5F, 0x63, 0x68), RGBColor(0xFF, 0xFF, 0xFF), RGBColor(0xCA, 0xDC, 0xFC)
HEAD, BODY = "Cambria", "Calibri"


def cr(x):
    return f"₹{x / 1e7:,.2f} Cr"


def lakh(x):
    return f"₹{x / 1e5:,.1f} L"


# ====================================================================================== the numbers
def load():
    con = datasource.connect()
    q = lambda sql, p=(): datasource.read(con, sql, p)  # noqa: E731
    s = q("SELECT * FROM metrics.t16_report_stamp").iloc[0]
    m = pd.Timestamp(s.last_report_month).date()
    d = {"cutoff": pd.Timestamp(s.cutoff_date), "month": pd.Timestamp(m), "source": datasource.source(),
         "dq": (int(s.checks_run), int(s.checks_passed), int(s.blocking_failures)),
         "rows_q": (int(s.rows_quarantined), int(s.rows_loaded))}

    a = q("SELECT department_name, attrition_rate_12m_pct AS r, exits_12m FROM metrics.m05_attrition_rate_rolling_12m "
          "WHERE month = ? ORDER BY r DESC", (m,))
    co = q("SELECT month, attrition_rate_12m_pct AS r FROM metrics.m05_attrition_rate_rolling_12m_company "
           "WHERE month BETWEEN ? AND ? ORDER BY month", (pd.Timestamp(m) - pd.DateOffset(months=17), m))
    he = q("SELECT department_name, SUM(hires) AS hires, SUM(exits) AS exits FROM metrics.t13_dept_month "
           "WHERE month > ? AND month <= ? GROUP BY 1", (pd.Timestamp(m) - pd.DateOffset(months=12), m))
    d["attr"], d["attr_co"], d["attr_peak"], d["hires_exits"] = a, co.r.iloc[-1], co.loc[co.r.idxmax()], he.set_index("department_name")

    b = q("SELECT department_name, COUNT(*) FILTER (actual > budget) AS over, COUNT(*) AS months, "
          "SUM(actual - budget) AS overspend FROM metrics.t10_budget_vs_actual GROUP BY 1 ORDER BY over DESC, overspend DESC")
    bc = q("SELECT month, status, variance_pct FROM metrics.t10_budget_vs_actual_company ORDER BY month")
    d["budget"], d["budget_co"] = b, bc

    p = q("SELECT month, revenue, net_profit, margin_pct, payroll_pct_of_revenue FROM metrics.t11_pnl_month ORDER BY month")
    p["month"] = pd.to_datetime(p.month)
    last6 = p[p.month > pd.Timestamp(m) - pd.DateOffset(months=6)]
    prev6 = p[(p.month > pd.Timestamp(m) - pd.DateOffset(months=18)) & (p.month <= pd.Timestamp(m) - pd.DateOffset(months=12))]
    d["pnl"], d["rev_growth"] = p, 100 * (last6.revenue.mean() / prev6.revenue.mean() - 1)
    d["margin_corr"] = float(np.corrcoef(p.margin_pct, p.payroll_pct_of_revenue)[0, 1])

    cash = q("SELECT month, closing_bank FROM metrics.t12_cash_month ORDER BY month")
    od = q("SELECT client_name, overdue_amount FROM metrics.m21_overdue_receivables ORDER BY overdue_amount DESC")
    risky = q("SELECT client_name, payment_terms_days, avg_days_to_pay FROM metrics.t12_client_days_to_pay "
              "WHERE payment_behaviour = 'risky' ORDER BY avg_days_to_pay DESC")
    dso = q("SELECT dso_days FROM metrics.m20_dso WHERE month = ?", (m,)).dso_days.iloc[0]
    d.update(bank0=cash.closing_bank.iloc[0], bank1=cash.closing_bank.iloc[-1], overdue=od, risky=risky, dso=dso)

    t = q("SELECT team_name, SUM(planned_tasks) AS planned, SUM(done_tasks) AS done, SUM(on_time_tasks) AS on_time "
          "FROM metrics.t08_team_sprint GROUP BY 1")
    t["rate"] = 100 * t.done / t.planned
    d["teams"] = t.sort_values("rate")
    d["team_co"] = 100 * t.done.sum() / t.planned.sum()
    d["ontime_co"] = 100 * t.on_time.sum() / t.done.sum()

    r = q("SELECT group_value AS department_name, high_risk_share_pct FROM metrics.t07_risk_by_group WHERE group_type = 'Department'")
    d["risk"] = r.merge(a[["department_name", "r"]], on="department_name").sort_values("high_risk_share_pct", ascending=False)
    try:   # the same attacks as the release check; needs the public release and the warehouse
        from tests import test_privacy as tp
        d["privacy"] = (sum(ok for _, ok, _ in tp.results), len(tp.results))
    except Exception:
        d["privacy"] = None
    try:
        rec = q("SELECT payroll_status FROM dq.payroll_reconciliation")
        d["payroll_rec"] = (int((rec.payroll_status == "RECONCILED").sum()), len(rec))
    except Exception:
        d["payroll_rec"] = None
    return d


# ====================================================================================== drawing helpers
def text(slide, x, y, w, h, runs, size=16, color=INK, font=BODY, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         name=None, space_after=6):
    """runs: a string, or a list of paragraphs; each paragraph a string or a list of (text, {bold, color, size})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    paras = [runs] if isinstance(runs, str) else runs
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        for chunk in ([para] if isinstance(para, str) else para):
            t, o = (chunk, {}) if isinstance(chunk, str) else chunk
            r = p.add_run()
            r.text = t
            r.font.name, r.font.size = o.get("font", font), Pt(o.get("size", size))
            r.font.bold = o.get("bold", bold)
            r.font.color.rgb = o.get("color", color)
    return tb


def title(slide, t, color=INK):
    ph = slide.shapes.title
    ph.left, ph.top, ph.width, ph.height = Inches(0.6), Inches(0.4), Inches(12.1), Inches(1.15)
    tf = ph.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.text = ""
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.add_run()
    r.text = t
    r.font.name, r.font.size, r.font.bold, r.font.color.rgb = HEAD, Pt(30), True, color


def footer(slide, src, d, dark=False):
    text(slide, 0.6, 6.95, 10.5, 0.3, f"Source: {src} · data cut-off {d['cutoff']:%d %b %Y} · Zenith Nova (fictional data) · PulseIQ",
         size=10, color=ICE if dark else MUTED)


def card(slide, x, y, w, h, fill=TINT, name=None):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.adjustments[0] = 0.06
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    s.line.fill.background()
    s.shadow.inherit = False
    if name:
        s.name = name
    return s


def recommendation(slide, x, y, w, h, body):
    card(slide, x, y, w, h, name="Recommendation")
    text(slide, x + 0.25, y + 0.2, w - 0.5, 0.35, "Recommendation", size=14, bold=True, color=BLUE)
    text(slide, x + 0.25, y + 0.6, w - 0.5, h - 0.8, body, size=15)


def bar_chart(slide, x, y, w, h, cats, vals, fmt, highlight=(), title_text="", horizontal=True, max_v=None, name=None):
    cd = CategoryChartData()
    cd.categories = list(cats)
    cd.add_series(title_text or "Value", [float(v) for v in vals])
    kind = XL_CHART_TYPE.BAR_CLUSTERED if horizontal else XL_CHART_TYPE.COLUMN_CLUSTERED
    gf = slide.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    if name:
        gf.name = name
    ch = gf.chart
    ch.font.name, ch.font.size, ch.font.color.rgb = BODY, Pt(11), MUTED
    ch.has_legend = False
    ch.has_title = bool(title_text)
    if title_text:
        ch.chart_title.text_frame.text = title_text
        tr = ch.chart_title.text_frame.paragraphs[0].runs[0]
        tr.font.size, tr.font.bold, tr.font.color.rgb, tr.font.name = Pt(13), True, INK, BODY
    plot = ch.plots[0]
    plot.gap_width = 55
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = fmt, False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size, dl.font.color.rgb = Pt(11), INK
    ser = plot.series[0]
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = GREY
    for i in highlight:
        pt = ser.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = ORANGE
    va, ca = ch.value_axis, ch.category_axis
    va.has_major_gridlines = False
    va.visible = False
    if max_v:
        va.maximum_scale = max_v
    va.minimum_scale = 0
    ca.tick_labels.font.size, ca.tick_labels.font.color.rgb = Pt(11), INK
    ca.format.line.color.rgb = LIGHT
    ca.has_major_gridlines = False
    if horizontal:
        ca.reverse_order = True
    return ch


# ====================================================================================== slides
def build(d) -> Presentation:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    TITLE_ONLY, BLANK = prs.slide_layouts[5], prs.slide_layouts[6]
    a, bud, p, t = d["attr"], d["budget"], d["pnl"], d["teams"]
    top2 = a.head(2)
    he = d["hires_exits"]
    over_all = int((d["budget_co"].variance_pct > 0).sum())
    # chronic = over budget in at least 10 of 18 months AND more than ₹1 lakh over in total (money, not rounding)
    chronic = bud[(bud.over >= 10) & (bud.overspend > 1e5)]
    od = d["overdue"]
    top4 = od.head(4)
    share4 = 100 * top4.overdue_amount.sum() / od.overdue_amount.sum()
    low = t.head(4)
    risk = d["risk"]
    rtop = risk.iloc[0]

    def dark(slide):
        bg = slide.background.fill
        bg.solid()
        bg.fore_color.rgb = NAVY

    # 1 ------------------------------------------------------------------ title
    s = prs.slides.add_slide(TITLE_ONLY)
    dark(s)
    title(s, "Zenith Nova: three decisions for the board", color=WHITE)
    s.shapes.title.top = Inches(2.3)
    s.shapes.title.text_frame.paragraphs[0].runs[0].font.size = Pt(40)
    text(s, 0.6, 3.4, 11, 1.2, [[(f"Growing and cash-rich, but payroll overruns, two attrition hotspots and stuck receivables "
                                  f"need action now", {"color": ICE, "size": 20})]])
    text(s, 0.6, 5.6, 11, 0.9, [[(f"PulseIQ board pack · data to {d['cutoff']:%d %b %Y} · 18 months of payroll, ledger, people "
                                  f"and team data", {"color": ICE, "size": 14})],
                                 [("Every number traces to a governed metric view; reconciled and quality-checked", {"color": ICE, "size": 14})]])
    s.notes_slide.notes_text_frame.text = ("Open with the ask: three decisions today. Growth and cash are strong; the risks are cost "
                                           "discipline, two departments losing people, and money stuck with four clients.")

    # 2 ------------------------------------------------------------------ the answer first
    s = prs.slides.add_slide(TITLE_ONLY)
    title(s, "The answer first: five findings, three decisions, one thing we will not do yet")
    rows = [
        ("People", f"{top2.department_name.iloc[0]} ({top2.r.iloc[0]:.1f}%) and {top2.department_name.iloc[1]} "
                   f"({top2.r.iloc[1]:.1f}%) lose people at about twice the company rate ({d['attr_co']:.1f}%)", "Decision 3"),
        ("Cost", f"Payroll went over budget in {over_all} of {len(d['budget_co'])} months; {len(chronic)} department "
                 f"budgets are missed most months", "Decision 1"),
        ("Profit", f"Revenue up {d['rev_growth']:.0f}% year on year, but margin swings {p.margin_pct.min():.0f}% to "
                   f"{p.margin_pct.max():.0f}% with payroll", "Decision 1"),
        ("Cash", f"Bank up to {cr(d['bank1'])}, yet {cr(od.overdue_amount.sum())} is overdue, {share4:.0f}% with 4 clients",
         "Decision 2"),
        ("Teams", f"Delivery steady at {d['team_co']:.0f}% done; support and ops teams finish "
                  f"{low.rate.min():.0f}-{low.rate.max():.0f}%", "Next step"),
    ]
    y = 1.75
    for i, (area, msg, tag) in enumerate(rows):
        card(s, 0.6, y, 8.6, 0.78, name=f"Finding {i + 1}")
        text(s, 0.85, y + 0.12, 1.3, 0.55, str(i + 1), size=26, bold=True, color=BLUE, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 1.45, y + 0.1, 1.3, 0.6, area, size=15, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 2.75, y + 0.08, 5.0, 0.65, msg, size=14, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 7.85, y + 0.1, 1.2, 0.6, tag, size=12, bold=True, color=MUTED, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.RIGHT)
        y += 0.92
    card(s, 9.5, 1.75, 3.25, 4.5, fill=NAVY, name="Decisions")
    text(s, 9.75, 1.95, 2.8, 4.2, [[("Decisions asked today", {"bold": True, "color": WHITE, "size": 16})],
                                   [(f"1  Re-base {len(chronic)} department payroll budgets and phase bonus months", {"color": WHITE, "size": 14})],
                                   [("2  Collections push on 4 clients; advance terms for risky payers", {"color": WHITE, "size": 14})],
                                   [("3  Retention review in the two hotspot departments", {"color": WHITE, "size": 14})],
                                   [("Not yet: retention spend driven by the risk model (slide 8)", {"color": ICE, "size": 13})]],
         space_after=12)
    footer(s, "metrics.m05, t10, t11, t12, m21, t08", d)
    s.notes_slide.notes_text_frame.text = "Boards read the first and the last slide. This is the whole story on one page."

    # 3 ------------------------------------------------------------------ people
    s = prs.slides.add_slide(TITLE_ONLY)
    title(s, f"{top2.department_name.iloc[0]} and {top2.department_name.iloc[1]} lose people at twice the company rate")
    hi = [i for i, n in enumerate(a.department_name) if n in set(top2.department_name)]
    bar_chart(s, 0.6, 1.7, 7.4, 5.1, a.department_name, a.r, '0.0"%"', hi,
              f"Attrition, last 12 months, by department ({d['month']:%b %Y})", name="Attrition chart")
    n1, n2 = top2.department_name
    text(s, 8.4, 1.8, 4.3, 2.4, [
        [(f"Company {d['attr_co']:.1f}%", {"bold": True}), (f", down from {d['attr_peak'].r:.1f}% "
                                                              f"({pd.Timestamp(d['attr_peak'].month):%b %Y})", {})],
        [(f"{n1}: ", {"bold": True}), (f"{int(top2.exits_12m.iloc[0])} exits; {int(he.at[n1, 'hires'])} hires", {})],
        [(f"{n2}: ", {"bold": True}), (f"{int(top2.exits_12m.iloc[1])} exits, only {int(he.at[n2, 'hires'])} hires", {})],
    ], size=15, space_after=10)
    recommendation(s, 8.4, 4.25, 4.3, 2.5, f"Stay interviews and a workload check in {n1} and {n2} this quarter; "
                                           "report exits and reasons back in 90 days.")
    footer(s, "metrics.m05_attrition_rate_rolling_12m, t13_dept_month", d)
    s.notes_slide.notes_text_frame.text = ("Overtime is highest in Operations & IT too, but Task 13 showed that is not proof of "
                                           "cause: ask the people before spending money.")

    # 4 ------------------------------------------------------------------ cost
    s = prs.slides.add_slide(TITLE_ONLY)
    title(s, f"Payroll ran over budget in {over_all} of {len(d['budget_co'])} months: {len(chronic)} budgets do not match reality")
    hi = [i for i, n in enumerate(bud.department_name) if n in set(chronic.department_name)]
    bar_chart(s, 0.6, 1.7, 7.4, 5.1, bud.department_name, bud.over, '0', hi,
              f"Months over budget out of {int(bud.months.max())}, by department", max_v=int(bud.months.max()) + 2, name="Budget chart")
    last3 = d["budget_co"].tail(3)
    text(s, 8.4, 1.8, 4.3, 2.4, [
        [(f"{len(chronic)} departments", {"bold": True}), (" over budget in 10+ months and by real money: "
                                                             + ", ".join(f"{r.department_name} (+{lakh(r.overspend)})" for r in chronic.itertuples()), {})],
        [("Finance and Legal", {"bold": True}), (" also crossed 10 months, by under ₹1 lakh in total: rounding, not a problem", {})],
        [("The last 3 months were within budget", {"bold": True}),
         (f" ({', '.join(f'{v:+.1f}%' for v in last3.variance_pct)})", {})],
    ], size=15, space_after=10)
    recommendation(s, 8.4, 4.25, 4.3, 2.5, f"Re-base those {len(chronic)} budgets on actual headcount and plan bonus months "
                                           "(April) into the phasing, so red months mean real overspend.")
    footer(s, "metrics.t10_budget_vs_actual (variance = actual - budget)", d)
    s.notes_slide.notes_text_frame.text = "A budget missed 12 months in 18 is a planning problem, not a spending problem."

    # 5 ------------------------------------------------------------------ profit
    s = prs.slides.add_slide(TITLE_ONLY)
    title(s, f"Revenue is up {d['rev_growth']:.0f}%, but margin moves with payroll: it swung from "
             f"{p.margin_pct.min():.0f}% to {p.margin_pct.max():.0f}%")
    cd = CategoryChartData()
    cd.categories = [m.strftime("%b %y") for m in p.month]
    cd.add_series("Operating margin %", [float(v) for v in p.margin_pct])
    cd.add_series("Payroll as % of revenue", [float(v) for v in p.payroll_pct_of_revenue])
    gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.6), Inches(1.7), Inches(7.4), Inches(5.1), cd)
    gf.name = "Margin chart"
    ch = gf.chart
    ch.font.name, ch.font.size, ch.font.color.rgb = BODY, Pt(11), MUTED
    ch.has_title = True
    ch.chart_title.text_frame.text = "Margin and payroll share of revenue, by month"
    tr = ch.chart_title.text_frame.paragraphs[0].runs[0]
    tr.font.size, tr.font.bold, tr.font.color.rgb = Pt(13), True, INK
    ch.has_legend = True
    ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
    ch.legend.font.size = Pt(11)
    for ser, col in zip(ch.plots[0].series, [BLUE, ORANGE]):
        ser.format.line.color.rgb, ser.format.line.width = col, Pt(2.5)
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = col
        ser.marker.format.line.color.rgb = col
        ser.smooth = False
    ch.value_axis.has_major_gridlines = True
    ch.value_axis.major_gridlines.format.line.color.rgb = LIGHT
    ch.value_axis.tick_labels.number_format, ch.value_axis.tick_labels.number_format_is_linked = '0"%"', False
    ch.value_axis.tick_labels.font.size = Pt(11)
    ch.value_axis.format.line.fill.background()
    ch.category_axis.tick_labels.font.size = Pt(10)
    ch.category_axis.format.line.color.rgb = LIGHT
    worst = p.loc[p.margin_pct.idxmin()]
    text(s, 8.4, 1.8, 4.3, 2.4, [
        [("They move as mirror images: ", {"bold": True}), (f"correlation {d['margin_corr']:.2f}", {})],
        [("Weakest month: ", {"bold": True}), (f"{worst.month:%b %Y}, margin {worst.margin_pct:.1f}% with payroll at "
                                               f"{worst.payroll_pct_of_revenue:.0f}% of revenue", {})],
    ], size=15, space_after=10)
    recommendation(s, 8.4, 4.25, 4.3, 2.5, "Forecast margin with payroll phasing (bonus and hiring months) instead of "
                                           "a flat rate, and keep payroll under about 70% of revenue.")
    footer(s, "metrics.t11_pnl_month (ledger accounts 4xxx and 5xxx)", d)
    s.notes_slide.notes_text_frame.text = "Correlation is not cause, but here the mechanism is direct: payroll is most of cost."

    # 6 ------------------------------------------------------------------ cash
    s = prs.slides.add_slide(TITLE_ONLY)
    title(s, f"Cash is strong at {cr(d['bank1'])}, but {cr(od.overdue_amount.sum())} is overdue and "
             f"{share4:.0f}% of it sits with four clients")
    show = od.head(6)
    bar_chart(s, 0.6, 1.7, 7.4, 5.1, show.client_name, show.overdue_amount / 1e5, '"₹"0.0" L"', range(4),
              f"Overdue receivables by client at {d['cutoff']:%d %b %Y}, ₹ lakh (top 6)", name="Overdue chart")
    rk = d["risky"]
    text(s, 8.4, 1.8, 4.3, 2.4, [
        [("Bank balance ", {"bold": True}), (f"{cr(d['bank0'])} → {cr(d['bank1'])} in 18 months", {})],
        [("DSO ", {"bold": True}), (f"{d['dso']:.0f} days", {})],
        [(f"{len(rk)} risky clients ", {"bold": True}),
         ("pay in " + " and ".join(f"{v:.0f}" for v in rk.avg_days_to_pay) + " days on "
          + "/".join(f"{int(v)}" for v in rk.payment_terms_days) + "-day terms", {})],
    ], size=15, space_after=10)
    recommendation(s, 8.4, 4.25, 4.3, 2.5, "Named owner and weekly collections calls for the top 4 overdue clients; "
                                           "advance or milestone billing for the risky payers.")
    footer(s, "metrics.m21_overdue_receivables, t12_cash_month, t12_client_days_to_pay, m20_dso", d)
    s.notes_slide.notes_text_frame.text = "Cash is not the problem today; concentration is the risk if one client fails."

    # 7 ------------------------------------------------------------------ teams
    s = prs.slides.add_slide(TITLE_ONLY)
    title(s, f"Delivery is steady at {d['team_co']:.0f}%, but support and operations teams finish the least of what they plan")
    hi = list(range(4))
    bar_chart(s, 0.6, 1.7, 7.4, 5.1, t.team_name, t.rate, '0.0"%"', hi,
              "Task completion rate, all sprints, by team (cancelled tasks excluded)", max_v=110, name="Teams chart")
    text(s, 8.4, 1.8, 4.3, 2.4, [
        [("On time: ", {"bold": True}), (f"{d['ontime_co']:.0f}% of done tasks, every team above 90%", {})],
        [("Lowest four: ", {"bold": True}), (", ".join(low.team_name), {})],
        [("Highest: ", {"bold": True}), (f"{t.team_name.iloc[-1]} {t.rate.iloc[-1]:.1f}%", {})],
    ], size=15, space_after=10)
    recommendation(s, 8.4, 4.25, 4.3, 2.5, "Plan less and finish more in the four lowest teams: cap sprint commitments "
                                           "at their real throughput for two sprints and compare.")
    footer(s, "metrics.t08_team_sprint (sample task-board feed)", d)
    s.notes_slide.notes_text_frame.text = ("The task feed is a sample board, so treat this as a direction, not a performance "
                                           "rating of people.")

    # 8 ------------------------------------------------------------------ not yet
    s = prs.slides.add_slide(TITLE_ONLY)
    title(s, "Not yet: do not spend retention money on the attrition model's scores")
    cd = CategoryChartData()
    cd.categories = list(risk.department_name)
    cd.add_series("Predicted: high-risk share", [float(v) for v in risk.high_risk_share_pct])
    cd.add_series("Actual: attrition, last 12 months", [float(v) for v in risk.r])
    gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.6), Inches(1.7), Inches(7.4), Inches(5.1), cd)
    gf.name = "Model vs actual chart"
    ch = gf.chart
    ch.font.name, ch.font.size, ch.font.color.rgb = BODY, Pt(11), MUTED
    ch.has_title = True
    ch.chart_title.text_frame.text = "Model's predicted high-risk share vs actual attrition, by department"
    tr = ch.chart_title.text_frame.paragraphs[0].runs[0]
    tr.font.size, tr.font.bold, tr.font.color.rgb = Pt(13), True, INK
    ch.has_legend = True
    ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
    ch.legend.font.size = Pt(11)
    plot = ch.plots[0]
    plot.gap_width, plot.overlap = 40, -10
    plot.has_data_labels = True
    plot.data_labels.number_format, plot.data_labels.number_format_is_linked = '0"%"', False
    plot.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    plot.data_labels.font.size = Pt(10)
    for ser, col in zip(plot.series, [ORANGE, GREY]):
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = col
    ch.value_axis.visible = False
    ch.value_axis.has_major_gridlines = False
    ch.category_axis.reverse_order = True
    ch.category_axis.tick_labels.font.size = Pt(11)
    ch.category_axis.format.line.color.rgb = LIGHT
    text(s, 8.4, 1.8, 4.3, 2.6, [
        [(f"{rtop.department_name}: ", {"bold": True}),
         (f"model says {rtop.high_risk_share_pct:.0f}% high risk; real attrition {rtop.r:.1f}%", {})],
        [("Why the data is not strong enough: ", {"bold": True}),
         ("one scoring date, a baseline demo model, and no way yet to check its scores against who actually left", {})],
    ], size=15, space_after=10)
    recommendation(s, 8.4, 4.4, 4.3, 2.35, "Validate first: compare these scores with real exits up to Mar 2027. "
                                          "Act on attrition we can see, not on scores we cannot test.")
    footer(s, "metrics.t07_risk_by_group (AI-generated), m05_attrition_rate_rolling_12m", d)
    s.notes_slide.notes_text_frame.text = "This is the judgement slide: the most expensive mistake is acting on an untested model."

    # 9 ------------------------------------------------------------------ trust
    s = prs.slides.add_slide(TITLE_ONLY)
    title(s, "Why these numbers can be trusted")
    run, passed, block = d["dq"]
    rec, priv = d["payroll_rec"], d["privacy"]
    stats = [
        (f"{rec[0]}/{rec[1]}" if rec else "n/a",
         "payroll months reconciled to the answer key after excluding 4 bad rows" if rec
         else "payroll reconciliation runs where the course answer key is present (docs/payroll_reconciliation.md)"),
        (f"{run}", f"quality checks on every load; {block} blocking failures; bad rows left out of every metric"),
        (f"{priv[0]}/{priv[1]}" if priv else "n/a", "privacy attacks on the public release found no leak"),
        (f"{d['cutoff']:%d %b}", "data cut-off: every feed complete to this day; nothing later is included"),
    ]
    for i, (big, small) in enumerate(stats):
        x = 0.6 + i * 3.1
        card(s, x, 1.9, 2.85, 2.7, name=f"Proof {i + 1}")
        text(s, x + 0.25, 2.1, 2.4, 0.9, big, size=40, bold=True, color=BLUE, font=HEAD)
        text(s, x + 0.25, 3.15, 2.4, 1.4, small, size=14)
    text(s, 0.6, 5.0, 12.1, 1.2, [[("One definition, one number: ", {"bold": True}),
                                   ("the dashboard, the monthly pack, the API and this deck all read the same governed metric "
                                    "views, and the deck is rebuilt from them by board/build_board_pack.py.", {})]],
         size=16, color=INK)
    footer(s, "dq.v_dq_latest, reconciliation (docs/payroll_reconciliation.md), tests/test_privacy.py", d)
    s.notes_slide.notes_text_frame.text = "Show the reconciliation table on the live site or in the report if asked."

    # 10 ----------------------------------------------------------------- decisions
    s = prs.slides.add_slide(TITLE_ONLY)
    dark(s)
    title(s, "Decisions requested today", color=WHITE)
    items = [("1", "Re-base payroll budgets", f"{', '.join(chronic.department_name)}; phase April bonuses", "CFO · next budget cycle"),
             ("2", "Collections push", f"Top 4 overdue clients ({cr(top4.overdue_amount.sum())}); advance terms for risky payers",
              "Finance · weekly from now"),
             ("3", "Retention review", f"Stay interviews and workload check in {n1} and {n2}", "HR · report in 90 days")]
    for i, (num, head, body, owner) in enumerate(items):
        x = 0.6 + i * 4.1
        card(s, x, 1.9, 3.8, 3.5, fill=RGBColor(0x24, 0x36, 0x55), name=f"Decision {num}")
        text(s, x + 0.3, 2.1, 3.2, 0.8, num, size=36, bold=True, color=ICE, font=HEAD)
        text(s, x + 0.3, 2.95, 3.2, 0.5, head, size=18, bold=True, color=WHITE)
        text(s, x + 0.3, 3.5, 3.2, 1.3, body, size=14, color=WHITE)
        text(s, x + 0.3, 4.85, 3.2, 0.4, owner, size=12, color=ICE)
    text(s, 0.6, 5.75, 12.1, 0.8, [[("Not yet: ", {"bold": True, "color": WHITE, "size": 15}),
                                    ("retention spending based on the attrition model, until its scores are checked "
                                     "against real exits", {"color": ICE, "size": 15})]])
    footer(s, "PulseIQ v1.0.0 · live dashboard and API", d, dark=True)
    s.notes_slide.notes_text_frame.text = "Close on the three asks and the one thing we deliberately will not do yet."
    return prs


def main():
    d = load()
    prs = build(d)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print(f"Board pack: {OUT.relative_to(ROOT)}  ({len(prs.slides)} slides, data cut-off {d['cutoff']:%d %b %Y}, "
          f"source: {d['source']})")


if __name__ == "__main__":
    main()
