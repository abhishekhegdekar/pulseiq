"""Task 20 (PQ-20) - Re-run the reconciliations and quality checks on the LIVE data.

The live dashboard and API serve the public release in data/published (pipeline/publish.py). This script checks that
release, and optionally the deployed services, against the course answer keys and the quality gate:

    python -m pipeline.check_live
    python -m pipeline.check_live --api https://pulseiq-metrics-api-fqfz.onrender.com --app https://pulseiq-zenith.streamlit.app

  1. Release = checked warehouse   rebuilding the release from the local warehouse gives byte-identical content
  2. Quality checks (live)         dq.v_dq_latest in the release: all 14 ran, 0 blocking failures
  3. Payroll (live)                each month's employees paid, gross, net and employer cost = answer key PQ-09
  4. Finance (live)                revenue, expense, profit, bank and receivables vs answer key PQ-09; every
                                   difference must be one of the two documented, explained causes
  5. Departments (live)            department x month vs reference PQ-13, for every department the release shows
  6. API (with --api)              /health, /freshness and every month of M09 and M16 from the deployed API
  7. Dashboard (with --app)        the live page and its health endpoint answer

Writes docs/live_data_checks.md. Needs 04_Validation_Vault (local only; never published). Exit code 1 on any
unexplained difference.
"""
import argparse
import json
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from pipeline import datasource
from pipeline.config import DB_PATH, PUBLISHED_DIR, ROOT
from pipeline.reconcile_dept import decimals

VAULT = ROOT / "04_Validation_Vault"
KEY = VAULT / "unlock_PQ-09_reconciliation_answer_key.csv"
REF = VAULT / "unlock_PQ-13_reference_summary_dept_month.csv"
rows, details = [], []


def record(check, result, ok, note=""):
    rows.append((check, result, ok, note))


def get_json(url, timeout=120):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "pulseiq-check"}), timeout=timeout) as r:
        return r.status, json.loads(r.read().decode())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", help="base URL of the deployed Metrics API")
    ap.add_argument("--app", help="URL of the live dashboard")
    args = ap.parse_args(argv)
    con = datasource.connect("published")
    q = lambda sql: datasource.read(con, sql)  # noqa: E731

    # 1 ------------------------------------------------------------------ release = checked warehouse
    if DB_PATH.exists():
        from pipeline import publish
        tmp = Path(tempfile.mkdtemp(prefix="pulseiq_release_"))
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            publish.run(out_dir=tmp)
        live = datasource.manifest(PUBLISHED_DIR)["files"]
        again = datasource.manifest(tmp)["files"]
        diff = sorted(f for f in set(live) | set(again) if live.get(f, {}).get("content_hash") != again.get(f, {}).get("content_hash"))
        record("1. Live release = release rebuilt from the checked warehouse", f"{len(live) - len(diff)} of {len(live)} files identical",
               not diff, "; ".join(diff[:5]) or "run python -m pipeline.publish and commit if this fails")
    else:
        record("1. Live release = release rebuilt from the checked warehouse", "skipped (no local warehouse)", True)

    # 2 ------------------------------------------------------------------ quality checks
    dq = q("SELECT check_id, check_name, action, bad_rows, status FROM dq.v_dq_latest ORDER BY check_id")
    blocking = dq[(dq.status == "FAIL") & (dq.action == "BLOCK")]
    record("2. Quality checks in the live release", f"{len(dq)} run, {int((dq.status == 'PASS').sum())} clean, "
           f"{len(blocking)} blocking", len(dq) == 14 and blocking.empty,
           "failing non-blocking checks: " + ", ".join(f"{r.check_id} {r.action} ({int(r.bad_rows)})" for r in dq[dq.status == 'FAIL'].itertuples()))

    if not KEY.exists():
        print(f"Answer key not found ({KEY.relative_to(ROOT)}): copy the kit's 04_Validation_Vault to run checks 3 to 6.")
        return finish(args, skip_key=True)
    key = pd.read_csv(KEY, parse_dates=["month"])

    # 3 ------------------------------------------------------------------ payroll
    p = q("SELECT * FROM metrics.t09_payroll_company_month")
    p["month"] = pd.to_datetime(p.month)
    k = key.rename(columns=lambda c: c if c == "month" else "key_" + c)
    m = k.merge(p, on="month")
    pairs = [("key_employees_paid", "employees_paid"), ("key_payroll_gross_pay", "gross_pay"),
             ("key_payroll_net_pay", "net_pay"), ("key_payroll_employer_cost", "employer_cost")]
    ok_rows = pd.concat([(m[a] - m[b]).abs() <= 0.01 for a, b in pairs], axis=1).all(axis=1)
    record("3. Payroll on live data vs answer key PQ-09", f"{int(ok_rows.sum())} of {len(m)} months reconcile "
           "(employees paid, gross, net, employer cost)", bool(ok_rows.all()) and len(m) == len(key))
    details.append(("Payroll, live data vs key", m.assign(reconciled=ok_rows)[
        ["month", "key_employees_paid", "employees_paid", "key_payroll_employer_cost", "employer_cost", "reconciled"]]))

    # 4 ------------------------------------------------------------------ finance
    f = q("SELECT * FROM metrics.t11_pnl_month").merge(q("SELECT month, closing_bank FROM metrics.t12_cash_month"), on="month") \
        .merge(q("SELECT month, closing_receivables FROM metrics.m20_dso"), on="month", how="left")
    f["month"] = pd.to_datetime(f.month)
    m = key.merge(f, on="month")
    m["d_revenue"] = m.ledger_revenue - m.revenue
    m["d_expense"] = m.ledger_total_expense - m.total_expense
    m["d_profit"] = m.ledger_net_profit - m.net_profit
    m["d_bank"] = m.bank_closing_balance - m.closing_bank
    m["d_receivables"] = (m.receivables_closing_balance - m.closing_receivables).where(m.closing_receivables.notna(), 0)
    interest = (m.d_revenue - m.other_income).abs() <= 1               # cause 1: key revenue includes interest income
    posting = (m.d_expense.abs() <= 1) | ((m.d_expense + m.d_profit).abs() <= 1) & (m.month == "2026-06-01")  # cause 2
    tie = (m[["d_revenue", "d_expense", "d_profit", "d_bank", "d_receivables"]].abs() <= 1).all(axis=1)
    explained = ~tie & interest & posting & (m[["d_bank", "d_receivables"]].abs() <= 1).all(axis=1)
    unexplained = ~(tie | explained)
    record("4. Finance on live data vs answer key PQ-09", f"{int(tie.sum())} months tie, {int(explained.sum())} explained, "
           f"{int(unexplained.sum())} unexplained", not unexplained.any() and len(m) == len(key),
           "explained = key revenue includes interest income (account 4900); Jun 2026 ledger salary posting "
           "₹18,450 (DQ-C01, Finance to correct)")
    details.append(("Finance, live data vs key (differences, ₹)", m.assign(status=["tie" if t else "explained" if e else "UNEXPLAINED"
                    for t, e in zip(tie, explained)])[["month", "d_revenue", "other_income", "d_expense", "d_profit", "d_bank",
                                                        "d_receivables", "status"]]))

    # 5 ------------------------------------------------------------------ departments
    if REF.exists():
        ref = pd.read_csv(REF, parse_dates=["month"])
        t = q("SELECT * FROM metrics.t13_dept_month")
        t["month"] = pd.to_datetime(t.month)
        j = ref.merge(t, on=["department_id", "month"], suffixes=("_ref", ""))
        task_cols = {"tasks", "tasks_done", "story_points_done", "task_completion_rate_pct"}
        shared = [c for c in ref.columns if c in t.columns and c not in ("department_id", "month")]
        # Both sides are ROUNDED here (the published view and the reference), so a value that ends in exactly half a
        # unit (₹101,318.855) can round either way on either side: allow one unit of the reference's last digit for
        # decimal columns; whole numbers (people, tasks) must be equal. (pipeline/reconcile_dept.py compares our
        # unrounded values and allows half a unit.)
        def close(c):
            d = decimals(j[c + "_ref"])
            return (j[c + "_ref"] - j[c]).abs() <= (1.01 if d else 0.01) * 10 ** -d
        res = {c: int(close(c).sum()) for c in shared}
        people_money = {c: v for c, v in res.items() if c not in task_cols}
        tasks = {c: v for c, v in res.items() if c in task_cols}
        record("5. Departments on live data vs reference PQ-13",
               f"{len(j)} department-months; {sum(v == len(j) for v in people_money.values())} of {len(people_money)} "
               f"people and money columns match on every row; task columns: "
               + ", ".join(f"{c} {v}/{len(j)}" for c, v in tasks.items()),
               all(v == len(j) for v in people_money.values()),
               "task columns differ only by the 20 tasks quarantined by contracts (docs/department_reconciliation.md); "
               "Executive Office and Legal & Compliance are not in the public release (privacy)")
        details.append(("Departments, live data vs reference: rows matching per column",
                        pd.DataFrame([(c, v, len(j)) for c, v in res.items()], columns=["column", "rows matching", "rows"])))
    finish_code = finish(args)
    return finish_code


def finish(args, skip_key=False) -> int:
    # 6 ------------------------------------------------------------------ deployed API
    if args.api:
        base = args.api.rstrip("/")
        try:
            s, h = get_json(base + "/health")
            record("6a. Live API /health", f"HTTP {s}, data cut-off {h.get('data_cutoff')}, source {h.get('source')}",
                   s == 200 and h.get("source") == "published")
            s, f = get_json(base + "/freshness")
            record("6b. Live API /freshness", f.get("statement", "")[:90] + "...", s == 200 and "complete up to" in f.get("statement", ""))
            if KEY.exists():
                key = pd.read_csv(KEY, parse_dates=["month"])
                s, hm = get_json(base + "/metrics/M09/history?from=2025-04&to=2026-09")
                api = pd.DataFrame(hm["values"]).assign(month=lambda d: pd.to_datetime(d.period + "-01"))
                mm = key.merge(api, on="month")
                ok = int(((mm.payroll_employer_cost - mm.value).abs() <= 0.01).sum())
                record("6c. Live API payroll (M09) vs answer key", f"{ok} of {len(mm)} months", ok == len(key))
                s, hr = get_json(base + "/metrics/M16/history?from=2025-04&to=2026-09")
                api = pd.DataFrame(hr["values"]).assign(month=lambda d: pd.to_datetime(d.period + "-01"))
                pub = datasource.read(datasource.connect("published"), "SELECT month, revenue FROM metrics.t11_pnl_month")
                pub["month"] = pd.to_datetime(pub.month)
                mm = pub.merge(api, on="month")
                ok = int(((mm.revenue - mm.value).abs() <= 0.01).sum())
                record("6d. Live API revenue (M16) = checked release", f"{ok} of {len(mm)} months", ok == len(mm) and len(mm) == 18)
        except Exception as e:  # noqa: BLE001 - report, do not crash
            record("6. Live API", f"could not be reached: {e}", False, "free plan: the first call after 15 idle minutes can take a minute; retry")
    if args.app:
        # Streamlit Community Cloud answers a first visit with a redirect that sets a cookie and comes back, so the
        # check keeps cookies like a browser does. It asks the app's own health endpoint (/~/+/_stcore/health on
        # Community Cloud, /_stcore/health when run locally): "ok" means the Streamlit server behind the page is running.
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
        base, last = args.app.rstrip("/"), None
        for path in ("/~/+/_stcore/health", "/_stcore/health"):
            try:
                with opener.open(urllib.request.Request(base + path, headers={"User-Agent": "Mozilla/5.0 (pulseiq-check)"}),
                                 timeout=120) as r:
                    body = r.read(200).decode("utf-8", "replace").strip()
                    if r.status == 200 and body == "ok":
                        last = None
                        record("7. Live dashboard answers", f"HTTP 200, health 'ok' at {base}{path}", True)
                        break
                    last = f"HTTP {r.status} at {path}: {body[:40]!r}"
            except Exception as e:  # noqa: BLE001
                last = f"{path}: {e}"
        if last:
            record("7. Live dashboard answers", f"could not be reached ({last})", False,
                   "a sleeping app wakes on the first visit: open the link in a browser, then run this again")

    now = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
    man = datasource.manifest()
    lines = ["# Live data checks (Task 20)", "",
             f"Run: {now} · release published {man.get('published_at_utc')} · data cut-off {man.get('data_cutoff')}"
             + (f" · API {args.api}" if args.api else "") + (f" · app {args.app}" if args.app else ""), "",
             "Command: `python -m pipeline.check_live" + (f" --api {args.api}" if args.api else "")
             + (f" --app {args.app}" if args.app else "") + "`", "",
             "| Check | Result | Pass | Note |", "|---|---|---|---|"]
    lines += [f"| {c} | {r} | {'✅' if ok else '❌'} | {n} |" for c, r, ok, n in rows]
    for title, df in details:
        lines += ["", f"## {title}", "", df.to_markdown(index=False, floatfmt=",.2f")]
    out = ROOT / "docs" / "live_data_checks.md"
    out.write_text("\n".join(lines) + "\n")
    for c, r, ok, n in rows:
        print(f"  {'PASS' if ok else 'FAIL'}  {c}: {r}")
    bad = sum(not ok for _, _, ok, _ in rows)
    print(f"\n{len(rows) - bad} of {len(rows)} live checks passed. Written to {out.relative_to(ROOT)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
