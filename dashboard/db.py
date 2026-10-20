"""The ONLY way the app reads data. It opens the database read-only and refuses anything
that is not a governed metric view (schema metrics) or the quality report (schema dq)."""
import re

import duckdb
import pandas as pd
import streamlit as st

from pipeline.config import DB_PATH

ALLOWED_SCHEMAS = {"metrics", "dq"}


@st.cache_data(ttl=600, show_spinner=False)
def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    schemas = set(re.findall(r"\b(?:from|join)\s+([a-z_]+)\.", sql, flags=re.I))
    if not schemas or not schemas <= ALLOWED_SCHEMAS:
        raise ValueError(f"The app may only read metric views; this query reads {schemas or 'nothing'}")
    if not DB_PATH.exists():
        st.error("No database yet. In the terminal run:  python run_pipeline.py")
        st.stop()
    con = duckdb.connect(str(DB_PATH), read_only=True)   # opened and closed per query: the pipeline can still write
    try:
        return con.execute(sql, list(params)).df()
    finally:
        con.close()
