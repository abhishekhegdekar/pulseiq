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


def fmt_month(d) -> str:
    return d.strftime("%b %Y")
