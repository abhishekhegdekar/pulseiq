"""Task 12 (PQ-12) - Invoices, receivables and cash flow.

Receivables ageing, days to pay by client, cash in versus cash out, and the collections priority list.
Reads ONLY metric views (dashboard/db.py refuses anything else).
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import BLUE, GREY, LAYOUT, ORANGE, PLOTLY_CONFIG, fmt_inr, fmt_month

st.title("Receivables and cash")

st.info("""**Open invoices are only SENT, OVERDUE and PARTIALLY_PAID.** DRAFT was never issued, and PAID and CANCELLED are closed.
Ageing is days past the due date at 30 Sep 2026. Bucket 0-30 also holds invoices that are not due yet.
Days to pay = last payment date − invoice date, for paid invoices.""")

age = query("SELECT * FROM metrics.t12_ageing_buckets ORDER BY sort_order")
checks = query("SELECT check_name AS \"Check\", value_a AS \"First total\", value_b AS \"Second total\", "
               "difference AS \"Difference\", status AS \"Status\" FROM metrics.t12_checks ORDER BY sort_order")
pri = query("SELECT * FROM metrics.t12_collection_priority ORDER BY overdue_amount DESC")
cli = query("SELECT * FROM metrics.t12_client_days_to_pay ORDER BY days_over_terms DESC")
cash = query("SELECT * FROM metrics.t12_cash_month ORDER BY month")

total, past = age.open_amount.sum(), age.past_due.sum()
old = age[age.sort_order >= 3].past_due.sum()
k = st.columns(5)
k[0].metric("Open receivables", fmt_inr(total))
k[1].metric("Past due", fmt_inr(past), f"{100 * past / total:.1f}% of open", delta_color="off")
k[2].metric("Over 60 days past due", fmt_inr(old))
k[3].metric("Open invoices", f"{int(age.invoices.sum())}")
k[4].metric("Bank balance, 30 Sep 2026", fmt_inr(cash.closing_bank.iloc[-1]))

left, right = st.columns(2)
with left:
    st.subheader(f"{100 * (total - past) / total:.0f}% of open money is not due yet; {fmt_inr(past)} is late")
    fig = go.Figure([
        go.Bar(x=age.bucket, y=age.not_yet_due, name="Not due yet", marker_color=GREY,
               hovertemplate="%{x}: ₹%{y:,.0f} not due yet<extra></extra>"),
        go.Bar(x=age.bucket, y=age.past_due, name="Past due", marker_color=ORANGE,
               hovertemplate="%{x} days: ₹%{y:,.0f} past due<extra></extra>"),
    ])
    fig.update_layout(**{**LAYOUT, "barmode": "stack", "bargap": 0.35, "showlegend": True,
                         "legend": dict(orientation="h", y=1.1, x=0)})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
with right:
    st.subheader("Bucket check")
    v = age.rename(columns={"bucket": "Days past due", "invoices": "Invoices", "open_amount": "Open amount",
                            "not_yet_due": "Not due yet", "past_due": "Past due"})[
        ["Days past due", "Invoices", "Open amount", "Not due yet", "Past due"]]
    st.dataframe(v.style.format({c: "₹{:,.0f}" for c in ["Open amount", "Not due yet", "Past due"]}), hide_index=True,
                 use_container_width=True)
    st.markdown(f"**Buckets add up to ₹{total:,.0f}**, the same as the ledger receivables account 1100 "
                f"({'✅ ties' if (checks.Status == 'TIES').all() else '⚠️ check below'}). "
                "No invoice is 31-60 days past due today, so that bucket is correctly zero.")

# ------------------------------------------------------------------ who to chase
st.header("Who to chase")
top = pri.head(3)
st.subheader(f"{top.client_name.iloc[0]}, {top.client_name.iloc[1]} and {top.client_name.iloc[2]} hold "
             f"{100 * top.overdue_amount.sum() / past:.0f}% of the overdue money")
pri["older_than_60_days"] = pd.to_numeric(pri.older_than_60_days).fillna(0)
p = pri.assign(priority=(pri.older_than_60_days > 0).map({True: "1 · Big and old", False: "2 · Recently late"}))
p = p.sort_values(["priority", "overdue_amount"], ascending=[True, False])
show = p.rename(columns={"client_name": "Client", "priority": "Priority", "overdue_invoices": "Overdue invoices",
                         "overdue_amount": "Overdue", "oldest_days_past_due": "Oldest (days past due)",
                         "older_than_60_days": "Over 60 days", "total_open": "All open"})[
    ["Priority", "Client", "Overdue", "Overdue invoices", "Oldest (days past due)", "Over 60 days", "All open"]]
st.dataframe(show.style.format({"Overdue": "₹{:,.0f}", "Over 60 days": lambda x: "–" if x == 0 else f"₹{x:,.0f}",
                                "All open": "₹{:,.0f}"}), hide_index=True, use_container_width=True,
             height=36 * (len(show) + 1) + 3)
st.caption("Sorted the way a collections team works: old debt first (it gets harder to collect), then by amount.")

st.header("Slow payers")
slow = cli.sort_values("days_over_terms", ascending=False).head(10).sort_values("days_over_terms")
worst = slow.iloc[-1]
st.subheader(f"{worst.client_name} pays {worst.days_over_terms:.0f} days after its terms; "
             f"{int((cli.days_over_terms > 15).sum())} of {len(cli)} clients run more than 15 days late")
fig = go.Figure([
    go.Bar(y=slow.client_name, x=slow.payment_terms_days, orientation="h", name="Agreed terms", marker_color=GREY,
           hovertemplate="%{y}: terms %{x} days<extra></extra>"),
    go.Bar(y=slow.client_name, x=slow.days_over_terms, orientation="h", name="Days over terms", marker_color=ORANGE,
           customdata=slow[["avg_days_to_pay", "paid_invoices"]],
           hovertemplate="%{y}: pays in %{customdata[0]:.1f} days on average (%{customdata[1]} paid invoices)<extra></extra>"),
])
fig.update_layout(**{**LAYOUT, "barmode": "stack", "height": 380, "showlegend": True,
                     "legend": dict(orientation="h", y=1.1, x=0)}, xaxis_title="Days from invoice to last payment")
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
with st.expander("All 28 clients"):
    a = cli.rename(columns={"client_name": "Client", "payment_behaviour": "Payer type", "payment_terms_days": "Terms (days)",
                            "paid_invoices": "Paid invoices", "avg_days_to_pay": "Average days to pay",
                            "days_over_terms": "Days over terms", "billed_and_paid": "Billed and paid"})[
        ["Client", "Payer type", "Terms (days)", "Average days to pay", "Days over terms", "Paid invoices", "Billed and paid"]]
    st.dataframe(a.style.format({"Average days to pay": "{:.1f}", "Days over terms": "{:+.1f}", "Billed and paid": "₹{:,.0f}"}),
                 hide_index=True, use_container_width=True)
    st.caption("Paid invoices only, so a slow client's average is its best case: what it still owes is not counted.")

# ------------------------------------------------------------------ cash
st.header("Cash in versus cash out")
months = cash.month.dt.date.tolist()
net = cash.net_cash.sum()
neg = int((cash.net_cash < 0).sum())
st.subheader(f"Cash grew by {fmt_inr(net)} in 18 months, but {neg} months still paid out more than came in")
fig = go.Figure([
    go.Bar(x=cash.month, y=cash.cash_in, name="Cash in", marker_color=BLUE,
           hovertemplate="%{x|%b %Y} in: ₹%{y:,.0f}<extra></extra>"),
    go.Bar(x=cash.month, y=cash.cash_out, name="Cash out", marker_color=ORANGE,
           hovertemplate="%{x|%b %Y} out: ₹%{y:,.0f}<extra></extra>"),
])
fig.update_layout(**{**LAYOUT, "barmode": "group", "bargap": 0.25, "showlegend": True,
                     "legend": dict(orientation="h", y=1.1, x=0)})
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
choice = st.select_slider("Month detail", options=months, value=months[-1], format_func=fmt_month)
c = cash[cash.month.dt.date == choice].iloc[0]
d = st.columns(6)
d[0].metric("Client receipts", fmt_inr(c.client_receipts))
d[1].metric("Salaries", fmt_inr(c.salaries_paid))
d[2].metric("Statutory", fmt_inr(c.statutory_paid))
d[3].metric("Vendors", fmt_inr(c.vendors_paid))
d[4].metric("GST", fmt_inr(c.gst_paid))
d[5].metric("Net cash", fmt_inr(c.net_cash))
st.markdown("**Insight:** profit is not cash. Salaries are paid the month after they are earned, so April 2025 shows almost "
            "no salary outflow, and that month's large net cash is timing, not performance. Month-to-month swings follow when "
            "clients pay, which is why the late payers above matter even in a profitable company.")

st.header("Checks")
st.dataframe(checks.style.format({"First total": "₹{:,.2f}", "Second total": "₹{:,.2f}", "Difference": "₹{:,.2f}"}),
             hide_index=True, use_container_width=True)

with st.expander("Think for yourself: a big client always pays at 75 days. Is that a risk?"):
    st.markdown("""
**It is a cash-timing risk more than a credit risk, and it depends on the terms.** Vaigai Foods & Beverages is close to this case: about
77 days on average against 45-day terms, on ₹8.4 Cr paid. Paying late but always paying is predictable, so I would treat it differently
from a client that is getting slower or has stopped paying. I would ask finance:
1. What are the agreed terms, and is 75 days a breach or an understanding?
2. Is it stable, or has it drifted up over the last few quarters?
3. How much of our receivables sit with this client, and could we cover payroll if this payment slipped by another month?
4. Does the contract charge late-payment interest, and is it worth enforcing given the size of the account?
""")
