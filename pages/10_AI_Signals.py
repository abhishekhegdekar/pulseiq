"""Task 14 (PQ-14) - AI signals: anomalies, forecasts and attrition risk, labelled as AI output.

No forecast month has an actual yet, so the page says so and adds a clearly labelled backtest of the same method.
Reads ONLY metric views (dashboard/db.py refuses anything else).
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import BLUE, GREY, LAYOUT, ORANGE, PLOTLY_CONFIG, fmt_inr, fmt_month

LABEL = "🤖 **AI-generated, for human review**"

st.title("AI signals")
st.warning("Everything on this page is **AI-generated, for human review**. These are leads and estimates, not facts, and no "
           "decision about a person should be made from them.")

an = query("SELECT * FROM metrics.t14_anomaly_by_reason")
pay = an[an.source == "Payroll"].sort_values("money_at_risk")
att = an[an.source == "Attendance"].sort_values("flags")
fv = query("SELECT * FROM metrics.t14_forecast_vs_actual ORDER BY metric, month")
err = query("SELECT * FROM metrics.t14_forecast_error ORDER BY forecast_month")
bt = query("SELECT * FROM metrics.t14_method_backtest ORDER BY origin, month")
bs = query("SELECT * FROM metrics.t14_backtest_summary ORDER BY origin")
risk = query("SELECT * FROM metrics.t07_risk_company ORDER BY as_of_date DESC LIMIT 1").iloc[0]
rd = query("""SELECT group_value, high_risk_share_pct, employees_scored FROM metrics.t07_risk_by_group
              WHERE group_type = 'Department' ORDER BY high_risk_share_pct""")

k = st.columns(4)
k[0].metric("Flags to review", f"{int(an['flags'].sum())}")
k[1].metric("Estimated money at risk", fmt_inr(pay.money_at_risk.sum()))
k[2].metric("Forecast months with actuals", f"{int(err.actual_value.notna().sum())} of {len(err)}")
k[3].metric("High-risk employees (share)", f"{100 * risk.high / risk.employees_scored:.1f}%")

# ------------------------------------------------------------------ anomalies
st.header("Anomalies")
top = pay.iloc[-1]
st.subheader(f"{top.reason} is the biggest payroll signal: {fmt_inr(top.money_at_risk)} across {int(top['flags'])} flags")
st.markdown(LABEL)
fig = go.Figure(go.Bar(y=pay.reason, x=pay.money_at_risk, orientation="h", marker_color=[GREY] * (len(pay) - 1) + [ORANGE],
                       customdata=pay[["flags", "avg_score"]], text=[fmt_inr(x) for x in pay.money_at_risk], textposition="outside",
                       cliponaxis=False,
                       hovertemplate="%{y}: ₹%{x:,.0f} over %{customdata[0]} flags, average score %{customdata[1]:.2f}<extra></extra>"))
fig.update_layout(**{**LAYOUT, "height": 300, "margin": dict(l=8, r=70, t=8, b=8)})
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
st.markdown(f"**In plain English:** the model marked {int(pay['flags'].sum())} payslips as unusual. The rupee figure is an estimate of how much "
            "money each payslip touches, not money lost. Start at the top, but look at the score too: the largest group averages only 0.73, "
            "while *deductions exceed gross pay* is small in rupees and scores highest (0.91).")

st.subheader(f"{int(att['flags'].sum())} attendance flags carry no rupee estimate")
st.markdown(LABEL)
fig = go.Figure(go.Bar(y=att.reason, x=att['flags'], orientation="h", marker_color=GREY, text=att['flags'].astype(int), textposition="outside",
                       cliponaxis=False, hovertemplate="%{y}: %{x} flags<extra></extra>"))
fig.update_layout(**{**LAYOUT, "height": 220, "margin": dict(l=8, r=40, t=8, b=8)})
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
st.markdown("**In plain English:** money at risk is blank for attendance by contract, so it is shown as a count and never as ₹0. "
            "Many of these will have a good reason, such as approved long leave. They are questions for HR, not findings.")

# ------------------------------------------------------------------ forecast
st.header("Forecast against actuals")
hc = fv[fv.metric == "headcount_end"]
act = hc[hc.actual.notna()]
fc = hc[hc.forecast.notna()]
last, first = act.iloc[-1], fc.iloc[0]
st.subheader(f"The forecast starts {last.actual - first.forecast:.0f} people below the last real headcount")
st.markdown(LABEL)


def band_chart(act, fc, hover):
    fig = go.Figure([
        go.Scatter(x=list(fc.month) + list(fc.month[::-1]), y=list(fc.upper_80) + list(fc.lower_80[::-1]), fill="toself",
                   fillcolor="rgba(42,120,214,0.15)", line=dict(width=0), name="80% range", hoverinfo="skip"),
        go.Scatter(x=act.month, y=act.actual, mode="lines+markers", name="Actual", line=dict(color=GREY, width=2),
                   marker=dict(size=6), hovertemplate="%{x|%b %Y} actual: " + hover + "<extra></extra>"),
        go.Scatter(x=fc.month, y=fc.forecast, mode="lines+markers", name="AI forecast", line=dict(color=BLUE, width=2, dash="dash"),
                   marker=dict(size=6), customdata=fc[["lower_80", "upper_80"]],
                   hovertemplate="%{x|%b %Y} forecast: " + hover + " (range %{customdata[0]:.1f} to %{customdata[1]:.1f})<extra></extra>"),
    ])
    fig.update_layout(**{**LAYOUT, "height": 340, "showlegend": True, "legend": dict(orientation="h", y=1.1, x=0)})
    return fig


st.plotly_chart(band_chart(act, fc, "%{y:.1f}"), use_container_width=True, config=PLOTLY_CONFIG)
st.markdown(f"**In plain English:** headcount jumped to {last.actual:.0f} in {fmt_month(last.month)}, but the forecast for "
            f"{fmt_month(first.month)} is {first.forecast:.1f}, with a top of range of {first.upper_80:.1f}. The method fits a straight line "
            "through 36 months, so it does not start from the latest month. Read this forecast as a long-run trend, and do not "
            "read it as a plan to lose 15 people.")

ar = fv[fv.metric == "attrition_rate_monthly_pct"]
aa, af = ar[ar.actual.notna()], ar[ar.forecast.notna()]
st.subheader(f"Attrition is forecast at {af.forecast.min():.1f}% to {af.forecast.max():.1f}% a month")
st.markdown(LABEL)
st.plotly_chart(band_chart(aa, af, "%{y:.2f}%"), use_container_width=True, config=PLOTLY_CONFIG)
st.markdown("**In plain English:** the shaded area is where the model expects the true value 8 times out of 10. It is wide compared "
            "with the forecast itself, so a single month inside the range tells you very little.")

# ------------------------------------------------------------------ forecast error
st.header("Forecast error")
st.error(f"**No forecast error can be measured yet.** All 6 forecast months (Oct 2026 – Mar 2027) are after the data cut-off of "
         "30 Sep 2026, so {} of 6 have actuals. Publishing a number here would be inventing it.".format(int(err.actual_value.notna().sum())))
e = err.assign(Month=err.forecast_month.dt.strftime("%b %Y")).rename(columns={
    "forecast_value": "Forecast", "lower_80": "Low (80%)", "upper_80": "High (80%)", "actual_value": "Actual",
    "abs_pct_error": "Error %", "status": "Status"})[["Month", "Forecast", "Low (80%)", "High (80%)", "Actual", "Error %", "Status"]]
st.dataframe(e.style.format({"Forecast": "{:.1f}", "Low (80%)": "{:.1f}", "High (80%)": "{:.1f}"}, na_rep="–"),
             hide_index=True, use_container_width=True)

st.subheader(f"What we can test: the same method, run on past months, missed by {bs.method_mape.min():.1f}% to {bs.method_mape.max():.1f}%")
st.markdown("🧮 **My own backtest of the AI method, for human review.** Not the model's reported accuracy.")
st.dataframe(bs.rename(columns={"trained_through": "Trained through", "months_measured": "Months measured",
                                "method_mape": "Method error %", "naive_mape": "Naive error %"})[
    ["Trained through", "Months measured", "Method error %", "Naive error %"]], hide_index=True, use_container_width=True)
done = bt[bt.actual.notna()].assign(Month=lambda d: d.month.dt.strftime("%b %Y"))
with st.expander("Month by month"):
    st.dataframe(done.rename(columns={"trained_through": "Trained through", "method_forecast": "Method forecast", "actual": "Actual",
                                      "naive_forecast": "Naive forecast", "method_error_pct": "Method error %",
                                      "naive_error_pct": "Naive error %"})[
        ["Trained through", "Month", "Method forecast", "Naive forecast", "Actual", "Method error %", "Naive error %"]],
        hide_index=True, use_container_width=True)
later = bs[bs.origin == bs.origin.max()].iloc[0]
early = bs[bs.origin == bs.origin.min()].iloc[0]
st.markdown(f"**In plain English:** I rebuilt the published method (a straight line through 36 months, plus half-strength seasonality). "
            "Trained through Sep 2026 it gives all 6 of the feed's numbers exactly, so it is the same method. Then I pretended to stand at earlier "
            f"months. From {later.trained_through} it was off by {later.method_mape:.2f}%, better than simply repeating the last month "
            f"({later.naive_mape:.2f}%). From {early.trained_through} it was off by {early.method_mape:.2f}%, much worse than repeating the "
            f"last month ({early.naive_mape:.2f}%), because hiring had stalled and the line kept climbing. So the method is only as good as "
            "the recent trend, and two tests are not enough to call it reliable.")

# ------------------------------------------------------------------ attrition risk
st.header("Attrition risk by department")
st.subheader(f"{int(risk.high)} of {int(risk.employees_scored)} people score High, by design of the model")
st.markdown(LABEL)
fig = go.Figure(go.Bar(y=rd.group_value, x=rd.high_risk_share_pct, orientation="h", marker_color=GREY,
                       customdata=rd.employees_scored, hovertemplate="%{y}: %{x:.1f}% of %{customdata} people<extra></extra>"))
fig.add_vline(x=10, line=dict(color=BLUE, width=1, dash="dot"), annotation_text="10% by design", annotation_position="top")
fig.update_layout(**{**LAYOUT, "height": 320, "margin": dict(l=8, r=8, t=24, b=8)}, xaxis_ticksuffix="%")
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
st.markdown("**In plain English:** High means the top 10% of scores, so about a tenth of the company is always High, even in a calm "
            "year. Use the differences between departments, and never a list of names. "
            f"{int(risk.stale_rows_excluded)} old scores were left out as stale. Model note: *{risk.model_note}*")

with st.expander("Think for yourself: forecast error was 12% last month. Is that good?"):
    st.markdown("""
**Not enough to say.** On its own, 12% means little. I would need to know:
1. **Error on what?** 12% of 440 people is about 53 people, which would be poor. 12% on monthly attrition of 1% is only 0.12 points.
2. **Compared with what?** If repeating last month's value is off by 15%, 12% is useful. If it is off by 3%, the model adds nothing.
   Our own backtest shows this can go either way.
3. **One month or a pattern?** One bad month can be a one-off, such as the Sep 2026 hiring jump.
4. **What decision depends on it?** A hiring budget tolerates more error than a cash plan.
5. **Was the actual inside the 80% range?** If not, the range is too narrow and that is a bigger worry than the point error.
""")
