"""Colour discipline: three colours, each with ONE meaning.
   BLUE   = people we have / people joining (the main measure)
   ORANGE = people leaving
   GREY   = context (everything that is not the point of the chart)"""
BLUE = "#2a78d6"
ORANGE = "#eb6834"
GREY = "#a3a29c"

LAYOUT = dict(
    margin=dict(l=8, r=8, t=8, b=8),
    height=320,
    showlegend=False,
    hovermode="closest",
    xaxis=dict(showgrid=False, title=None),
    yaxis=dict(gridcolor="rgba(128,128,128,0.18)", zeroline=False, title=None),
    font=dict(size=13),
)
PLOTLY_CONFIG = {"displayModeBar": False}

# Phase 2 additions -------------------------------------------------------------------------------
# Categories that need their own colour (leave types, exit types) take the fixed categorical order
# below, never cycled, and always with a legend. Order was checked for colour-blind separation.
CATEGORICAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]

# Heatmaps (magnitude): one hue, light -> dark
SEQUENTIAL_BLUE = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]

# Status (traffic lights). Reserved for status only and ALWAYS shown with an icon + word, never colour alone.
STATUS = {"Green": ("#0ca30c", "🟢"), "Amber": ("#fab219", "🟠"), "Red": ("#d03b3b", "🔴"),
          "No target": ("#a3a29c", "⚪"), "No budget": ("#a3a29c", "⚪")}

# Shading for context bands (holidays) on time charts
BAND = "rgba(163,162,156,0.18)"


def fmt_pct(x, digits=1) -> str:
    return "n/a" if x is None else f"{100 * x:.{digits}f}%"


def fmt_inr(x) -> str:
    """Indian style short money: 1.23 Cr / 4.56 L."""
    if x is None:
        return "n/a"
    a = abs(x)
    if a >= 1e7:
        return f"₹{x / 1e7:,.2f} Cr"
    if a >= 1e5:
        return f"₹{x / 1e5:,.2f} L"
    return f"₹{x:,.0f}"


def fmt_month(d) -> str:
    return d.strftime("%b %Y")
