"""Task 11 (PQ-11) - Profit and loss, and expense analytics.

Revenue, expenses and margin by month, a P&L table with a month selector, expenses by category, top 10 vendors,
and a tie-out to the books. Reads ONLY metric views and the dq tie-out (dashboard/db.py refuses anything else).
"""
import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import BLUE, GREY, LAYOUT, ORANGE, PLOTLY_CONFIG, fmt_inr, fmt_month

st.title("Profit and loss")

st.info("""**How to read this page.** Only **detail accounts** are counted. The five **group accounts** (1000, 2000, 3000, 4000,
5000) are headings, so a group and its children are never added together. Revenue = accounts 4001-4004. Net profit =
all income less all expenses, including interest income (M17). Margin = net profit ÷ revenue (M18).""")

PERIODS = {"All 18 months": ("2025-04-01", "2026-09-01"),
           "FY 2026-27 to date (Apr – Sep 2026)": ("2026-04-01", "2026-09-01"),
           "FY 2025-26 (Apr 2025 – Mar 2026)": ("2025-04-01", "2026-03-01")}
period = st.radio("Period", list(PERIODS), horizontal=True)
start, end = (pd.Timestamp(x) for x in PERIODS[period])

pnl = query("SELECT * FROM metrics.t11_pnl_month WHERE month BETWEEN ? AND ? ORDER BY month", (start, end))
rev, exp, prof = pnl.revenue.sum(), pnl.total_expense.sum(), pnl.net_profit.sum()
pay = pnl.payroll_expense.sum()

k = st.columns(5)
k[0].metric("Revenue", fmt_inr(rev))
k[1].metric("Total expenses", fmt_inr(exp))
k[2].metric("Net profit", fmt_inr(prof))
k[3].metric("Margin", f"{100 * prof / rev:.1f}%")
k[4].metric("Payroll % of revenue", f"{100 * pay / rev:.1f}%")

left, right = st.columns(2)
with left:
    st.subheader(f"Revenue beat expenses in all {len(pnl)} months" if (pnl.net_profit > 0).all()
                 else "Revenue vs expenses by month")
    fig = go.Figure([
        go.Bar(x=pnl.month, y=pnl.revenue, name="Revenue", marker_color=BLUE,
               hovertemplate="%{x|%b %Y} revenue: ₹%{y:,.0f}<extra></extra>"),
        go.Bar(x=pnl.month, y=pnl.total_expense, name="Expenses", marker_color=GREY,
               hovertemplate="%{x|%b %Y} expenses: ₹%{y:,.0f}<extra></extra>"),
    ])
    fig.update_layout(**{**LAYOUT, "barmode": "group", "bargap": 0.25, "showlegend": True,
                         "legend": dict(orientation="h", y=1.1, x=0)})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
with right:
    worst, best = pnl.loc[pnl.margin_pct.idxmin()], pnl.loc[pnl.margin_pct.idxmax()]
    st.subheader(f"Margin ranged from {worst.margin_pct:.1f}% ({fmt_month(worst.month)}) to "
                 f"{best.margin_pct:.1f}% ({fmt_month(best.month)})")
    fig = go.Figure(go.Scatter(x=pnl.month, y=pnl.margin_pct, mode="lines+markers", line=dict(color=BLUE, width=2),
                               marker=dict(size=7), hovertemplate="%{x|%b %Y}: %{y:.2f}%<extra></extra>"))
    fig.add_hline(y=100 * prof / rev, line=dict(color=GREY, width=1, dash="dot"),
                  annotation_text="period margin", annotation_position="top left")
    fig.update_layout(**LAYOUT, yaxis_ticksuffix="%")
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

# ------------------------------------------------------------------ P&L table with a month selector
st.header("P&L table")
months = pnl.month.dt.date.tolist()
choice = st.select_slider("Month", options=months, value=months[-1], format_func=fmt_month)
lines = query("""SELECT section, section_order, account_code, account_name, amount FROM metrics.t11_pnl_statement
                 WHERE month = ? ORDER BY section_order, account_code""", (choice,))
m = pnl[pnl.month.dt.date == choice].iloc[0]


def row(label, amount, bold=False):
    return {"Line": f"**{label}**" if bold else f"    {label}", "Amount": amount, "% of revenue": 100 * amount / m.revenue}


table = []
for section, label in [("Revenue", "Total revenue"), ("Other income", "Other income"), ("Payroll", "Payroll"),
                       ("Operating expenses", "Operating expenses"),
                       ("Depreciation and bank charges", "Depreciation and bank charges")]:
    part = lines[lines.section == section]
    for _, x in part.iterrows():
        table.append(row(x.account_name, x.amount))
    table.append(row(label, part.amount.sum(), True))
table.append(row("Total expenses", m.total_expense, True))
table.append(row("Net profit", m.net_profit, True))
show = pd.DataFrame(table)
show["Line"] = show.Line.str.replace("**", "", regex=False)
st.subheader(f"{fmt_month(pd.Timestamp(choice))}: net profit {fmt_inr(m.net_profit)} on revenue {fmt_inr(m.revenue)}, "
             f"margin {m.margin_pct:.2f}%")
st.dataframe(show.style.format({"Amount": "₹{:,.2f}", "% of revenue": "{:.1f}%"}), hide_index=True,
             use_container_width=True, height=36 * (len(show) + 1) + 3)

# ------------------------------------------------------------------ categories and vendors
st.header("Where the money goes")
ven = query("""SELECT vendor_name, category, SUM(bills) AS bills, SUM(spend) AS spend FROM metrics.t11_vendor_month
               WHERE month BETWEEN ? AND ? GROUP BY 1, 2""", (start, end))
cat = query("""SELECT account_name, SUM(amount) AS amount FROM metrics.t11_pnl_statement
               WHERE month BETWEEN ? AND ? AND section IN ('Operating expenses', 'Depreciation and bank charges')
               GROUP BY 1 ORDER BY 2""", (start, end))
other = cat.amount.sum()
top = ven.sort_values("spend", ascending=False).head(10).sort_values("spend")
left, right = st.columns(2)
with left:
    st.subheader(f"Payroll is {100 * pay / exp:.0f}% of expenses; here is the other {fmt_inr(other)}")
    colors = [BLUE if i >= len(cat) - 2 else GREY for i in range(len(cat))]
    fig = go.Figure(go.Bar(y=cat.account_name, x=cat.amount, orientation="h", marker_color=colors,
                           hovertemplate="%{y}: ₹%{x:,.0f}<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "height": 420})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.caption("From the ledger, after the March 2026 accrual and its April reversal. Payroll accounts 5001-5005 are left "
               "out so the smaller categories stay readable.")
with right:
    st.subheader(f"Top 10 vendors are {100 * top.spend.sum() / ven.spend.sum():.0f}% of vendor spend")
    fig = go.Figure(go.Bar(y=top.vendor_name, x=top.spend, orientation="h", marker_color=BLUE,
                           customdata=top[["category", "bills"]],
                           hovertemplate="%{y}<br>%{customdata[0]}: ₹%{x:,.0f} (%{customdata[1]} bills)<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "height": 420})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.caption("Amounts before GST, because GST is recoverable and is not a cost.")

# ------------------------------------------------------------------ findings
st.header("Three findings")
all_pnl = query("SELECT * FROM metrics.t11_pnl_month ORDER BY month")
low = all_pnl.sort_values("margin_pct").head(4)
april = all_pnl[all_pnl.month.dt.month == 4]
july = all_pnl[all_pnl.month.dt.month == 7]
all_ven = query("SELECT category, SUM(spend) AS spend FROM metrics.t11_vendor_month GROUP BY 1")
rent_cloud = all_ven[all_ven.category.isin(["Office Rent", "Cloud Hosting"])].spend.sum()
st.markdown(f"""
1. **The four weakest months are the same two calendar months each year.** {', '.join(fmt_month(x) for x in sorted(low.month))} are
   the four lowest margins. April carries the annual bonus, so payroll takes {april.payroll_pct_of_revenue.iloc[0]:.0f}% and
   {april.payroll_pct_of_revenue.iloc[1]:.0f}% of revenue. July has no bonus: there the cause is the year's weakest revenue
   against steady payroll. A margin dip in those months is the pattern, not a new problem.
2. **Payroll, not vendors, decides the margin.** Payroll is {100 * all_pnl.payroll_expense.sum() / all_pnl.total_expense.sum():.0f}% of all
   expenses and {100 * all_pnl.payroll_expense.sum() / all_pnl.revenue.sum():.0f}% of revenue. One point of payroll-to-revenue moves
   profit by about {fmt_inr(all_pnl.revenue.sum() / 18 / 100)} a month.
3. **Vendor spend is concentrated, so a few contracts matter.** Rent and cloud hosting are
   {100 * rent_cloud / all_ven.spend.sum():.0f}% of vendor spend ({fmt_inr(rent_cloud)}), from only five vendors. These are the
   contracts to renegotiate first.

**Watch out:** a ₹18,00,000 Professional Fees accrual was booked on 31 Mar 2026 and reversed on 1 Apr 2026. It nets to zero, but it
pulls March's margin down by 2.4 points and lifts April's by 2.2 points, so do not read that month-to-month move as performance.
""")

# ------------------------------------------------------------------ tie-out
st.header("Tie-out")
checks = query("SELECT check_name AS \"Check\", value_a AS \"First total\", value_b AS \"Second total\", difference AS \"Difference\", "
               "status AS \"Status\" FROM metrics.t11_checks ORDER BY sort_order")
st.subheader(f"{int((checks.Status == 'TIES').sum())} of {len(checks)} checks inside the books tie")
st.dataframe(checks.style.format({"First total": "₹{:,.2f}", "Second total": "₹{:,.2f}", "Difference": "₹{:,.2f}"}),
             hide_index=True, use_container_width=True)
groups = query("SELECT is_group AS \"Group account?\", statement AS \"Statement\", accounts AS \"Accounts\", "
               "journal_lines AS \"Journal lines\" FROM metrics.t11_account_groups ORDER BY 1, 2")
with st.expander("Group accounts vs detail accounts"):
    st.dataframe(groups, hide_index=True, use_container_width=True)
    st.caption("All 6,784 journal lines sit on detail accounts, so filtering to is_group = 'N' removes nothing today. "
               "The filter stays in the view so a future posting to a heading cannot be double counted.")

try:
    tie = query("SELECT * FROM dq.finance_tieout ORDER BY month")
except duckdb.Error:
    tie = pd.DataFrame()
st.subheader("Monthly tie-out to the headline finance figures")
st.caption("The README sheet lists row counts only and has no profit figures. The monthly revenue, expense, profit, bank and "
           "receivables figures are in the answer key in the validation vault, so that is what we tie to.")
if tie.empty:
    st.warning("Answer key not present on this machine. Copy 04_Validation_Vault into the repository folder and run the "
               "pipeline to fill this table.")
else:
    n_tie, n_exp = int((tie.status == "TIES").sum()), int((tie.status == "EXPLAINED").sum())
    st.markdown(f"**{n_tie} months tie exactly, {n_exp} explained, {int((tie.status == 'DIFFERENCE').sum())} unexplained.**")
    v = tie.rename(columns={"our_revenue": "Revenue", "diff_revenue": "Δ revenue", "our_net_profit": "Net profit",
                            "diff_net_profit": "Δ profit", "diff_expense": "Δ expense", "diff_bank": "Δ bank",
                            "diff_receivables": "Δ receivables", "status": "Status", "explanation": "Why"})
    v["Month"] = v.month.dt.strftime("%b %Y")
    st.dataframe(v[["Month", "Revenue", "Δ revenue", "Δ expense", "Net profit", "Δ profit", "Δ bank", "Δ receivables",
                    "Status", "Why"]].style.format({c: "₹{:,.2f}" for c in ["Revenue", "Δ revenue", "Δ expense", "Net profit",
                                                                             "Δ profit", "Δ bank", "Δ receivables"]}),
                 hide_index=True, use_container_width=True, height=36 * (len(v) + 1) + 3)

with st.expander("Think for yourself: revenue grew but margin fell"):
    st.markdown("""
| Possible cause | Data that would prove it |
|---|---|
| **Payroll grew faster than revenue** (hiring, pay revision, bonus) | Payroll % of revenue (M19) rising, with headcount (M01) and cost per head (M10) showing which of the two drove it |
| **Lower-value revenue** (discounts, or a shift to a cheaper service line) | Revenue by account 4001-4004, and average invoice subtotal per client over time |
| **A jump in non-payroll cost or a one-off** (cloud, rent, an accrual) | Expense by account and month, top vendors, and manual journals (`source_type = 'MANUAL'`) |
""")
