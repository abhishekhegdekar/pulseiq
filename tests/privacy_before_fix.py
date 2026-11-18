"""Task 18 break-it evidence: what an attacker could work out BEFORE complementary suppression.

Builds a release in a temporary folder exactly like pipeline.publish, but WITHOUT the second privacy rule (no group
hidden to protect another), runs the same attacks as tests/test_privacy.py and prints what leaks. Then shows the same
attack on the real release. The real data/published folder is never touched.

    python -m tests.privacy_before_fix
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def build_unprotected(out: Path):
    from pipeline import publish
    publish.complement_departments = lambda con: pd.DataFrame(columns=["department_id", "department_name"])
    publish.GROUP_VIEWS = []
    publish.run(out_dir=out)


def attack(folder: Path, label: str):
    os.environ["PULSEIQ_PUBLISHED_DIR"] = str(folder)
    from pipeline import datasource
    con = datasource.connect("published", published_dir=folder)
    m = "2026-09-01"
    co = con.execute("SELECT employer_cost FROM metrics.t09_payroll_company_month WHERE month = ?", [m]).fetchone()[0]
    rows = con.execute("SELECT department_name, employer_cost FROM metrics.t09_payroll_dept_month WHERE month = ?", [m]).df()
    lv = con.execute("SELECT job_level FROM metrics.t09_payroll_level_month WHERE month = ?", [m]).df()
    missing = 11 - len(rows)
    print(f"\n{label}")
    print(f"  Sep 2026 company payroll ₹{co:,.0f} - sum of the {len(rows)} departments shown ₹{rows.employer_cost.sum():,.0f}"
          f" = ₹{co - rows.employer_cost.sum():,.0f}")
    print(f"  departments missing: {missing} -> "
          + ("LEAK: that is ONE department's pay (Executive Office, 1 person = one person's pay)" if missing == 1
             else "safe: the difference is the combined pay of several groups, no single group can be isolated"))
    print(f"  job levels shown: {', '.join(lv.job_level)}")


if __name__ == "__main__":
    tmp = Path(tempfile.mkdtemp(prefix="pulseiq_unprotected_"))
    build_unprotected(tmp)
    attack(tmp, "BEFORE the fix (release without complementary suppression)")
    code = subprocess.run([sys.executable, "-m", "tests.test_privacy"], cwd=ROOT,
                          env=dict(os.environ, PULSEIQ_PUBLISHED_DIR=str(tmp)), capture_output=True, text=True)
    print("\n  tests/test_privacy.py on the unprotected release:")
    print("  " + "\n  ".join(l for l in code.stdout.splitlines() if l.strip().startswith(("FAIL", "PASS")) or "attacks" in l))
    attack(ROOT / "data" / "published", "AFTER the fix (the real release in data/published)")
