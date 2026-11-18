"""Task 19 - Metrics API checks, run against the PUBLIC release (what the deployed API serves) with the warehouse as
the ground truth.

    python -m tests.test_api          (after python run_pipeline.py and python -m pipeline.publish)

Checks the completion list: each endpoint returns a definition and a source, lineage covers 5 metrics end to end,
freshness is stated, the examples in docs/api.md work. Plus: values equal the governed views, privacy holds.
"""
import os
import re
import sys
import warnings
from pathlib import Path

os.environ["PULSEIQ_DATA_SOURCE"] = "published"
# Starlette suggests a newer HTTP client for its test client; the pinned httpx works, so the notice is only noise
warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`")

import duckdb  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.main import METRICS, app  # noqa: E402
from pipeline import lineage  # noqa: E402
from pipeline.config import DB_PATH  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
client = TestClient(app)
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))


wh = duckdb.connect(str(DB_PATH), read_only=True)

# ------------------------------------------------------------------ every endpoint: definition + source + freshness
for mid in METRICS:
    r = client.get(f"/metrics/{mid}")
    b = r.json()
    check(f"/metrics/{mid}: 200 with value, definition, formula and source",
          r.status_code == 200 and b.get("value") is not None and b.get("definition") and b.get("formula")
          and b.get("source", {}).get("view") and b.get("source", {}).get("raw_files"), str(b)[:200])
    check(f"/metrics/{mid}: last refresh and freshness statement", b.get("last_refresh", {}).get("data_cutoff")
          and "complete up to" in b.get("freshness", ""))
    want = wh.execute(f"SELECT value FROM ({METRICS[mid]['company']}) WHERE month = ?", [b["period"] + "-01"]).fetchone()[0]
    check(f"/metrics/{mid}: value equals the governed view in the warehouse",
          abs(float(want) - float(b["value"])) < 10 ** -METRICS[mid]["decimals"] + 1e-9, (want, b["value"]))
    h = client.get(f"/metrics/{mid}/history?from=2025-10&to=2026-09").json()
    check(f"/metrics/{mid}/history: 12 months with definition and lineage",
          len(h.get("values", [])) == 12 and h.get("definition") and h.get("lineage"))

lst = client.get("/metrics").json()
check("/metrics lists exactly the 5 metrics with definitions",
      [m["metric_id"] for m in lst["metrics"]] == list(METRICS) and all(m["definition"] for m in lst["metrics"]))
f = client.get("/freshness").json()
check("/freshness: cut-off, load time, feeds, schedule and a statement",
      f["data_cutoff"] and f["loaded_at_utc"] and len(f["feeds"]) >= 4 and f["refresh_schedule"] and f["statement"])
check("/health is ok", client.get("/health").json().get("status") == "ok")

# ------------------------------------------------------------------ department values and privacy
b = client.get("/metrics/M09?department=D03&month=2026-03").json()
want = wh.execute("SELECT employer_cost FROM metrics.m09_payroll_cost WHERE department_id='D03' AND month='2026-03-01'").fetchone()[0]
check("Department value equals the governed view", abs(b["value"] - want) < 0.01, (b["value"], want))
for d in ("D00", "D10"):
    r = client.get(f"/metrics/M09?department={d}")
    check(f"Hidden department {d} is refused (404), never a number", r.status_code == 404 and "privacy" in r.json()["detail"])
hist = client.get("/metrics/M09/history?department=D00&from=2025-04&to=2026-09").json()
check("History for a hidden department returns no values", hist.get("values") == [])

# ------------------------------------------------------------------ bad requests
for path, code in [("/metrics/M99", 404), ("/metrics/M01?month=2026-12", 404), ("/metrics/M20?department=D01", 400),
                   ("/metrics/M01?month=26-3", 422), ("/metrics/M01?department=X1", 422)]:
    check(f"{path} -> {code}", client.get(path).status_code == code, client.get(path).status_code)

# ------------------------------------------------------------------ the examples in docs/api.md work
doc = (ROOT / "docs" / "api.md").read_text()
calls = re.findall(r'curl "\$API(/[^"]+)"', doc)
bad = [c for c in calls if client.get(c).status_code != 200]
check(f"All {len(calls)} curl examples in docs/api.md return 200", calls and not bad, bad)
errs = re.findall(r"\| `(/metrics[^`]+)` \| (\d{3}) \|", doc)
bad = [(p, c) for p, c in errs if client.get(p).status_code != int(c)]
check(f"All {len(errs)} documented error examples return their documented code", errs and not bad, bad)

# ------------------------------------------------------------------ lineage
problems = lineage.check(wh)
check("Lineage: every raw column, warehouse table, view and page named exists", not problems, problems[:5])
check("Lineage covers the same 5 metrics as the API, raw file to consumers",
      set(lineage.LINEAGE) == set(METRICS) and all(l["raw"] and l["views"] and l["consumers"]["API"]
                                                   for l in lineage.LINEAGE.values()))
ldoc = (ROOT / "docs" / "lineage.md").read_text()
check("docs/lineage.md has one diagram per metric plus the overview", ldoc.count("```mermaid") == len(METRICS) + 1)

if __name__ == "__main__":
    for name, ok, detail in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   -> {detail}"))
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed} of {len(results)} API checks passed.")
    sys.exit(0 if passed == len(results) else 1)
