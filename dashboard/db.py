"""The ONLY way the app reads data. Reads governed metric views (schema metrics) and the quality report (schema dq),
nothing else, from the local warehouse or from the published release on the live site (pipeline/datasource.py)."""
import pandas as pd
import streamlit as st

from pipeline import datasource

ALLOWED_SCHEMAS = datasource.ALLOWED_SCHEMAS


@st.cache_resource(show_spinner=False)
def _published_connection():
    return datasource.connect("published")      # in-memory views over data/published/*.parquet, built once


@st.cache_data(ttl=600, show_spinner=False)
def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    datasource.check_sql(sql)
    src = datasource.source()
    if src == "none":
        st.error("No data yet. In the terminal run:  python run_pipeline.py")
        st.stop()
    if src == "published":
        cur = _published_connection().cursor()   # one cursor per query: safe with several viewers at once
        try:
            return cur.execute(sql, list(params)).df()
        finally:
            cur.close()
    con = datasource.connect("warehouse")        # opened and closed per query: the pipeline can still write
    try:
        return con.execute(sql, list(params)).df()
    finally:
        con.close()


def is_public_release() -> bool:
    return datasource.source() == "published"


def answer_key_note(default_message: str) -> str:
    """Pages that compare with the course answer keys say why the comparison is not on the live site."""
    if is_public_release():
        return ("The comparison with the course answer key runs on the internal warehouse only: the answer keys stay "
                "local (validation-vault rule), so they are not part of the public release. The result is in "
                "docs/live_data_checks.md and the project report.")
    return default_message
