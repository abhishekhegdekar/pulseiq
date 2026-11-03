"""Task 11 (PQ-11) - Tie our P&L, bank and receivables to the answer key, month by month.

The README sheet of the dataset has no profit figures, only row counts. The monthly finance totals live in
04_Validation_Vault/unlock_PQ-09_reconciliation_answer_key.csv, so that is what we tie to:
  ledger_revenue, ledger_total_expense, ledger_net_profit, bank_closing_balance, receivables_closing_balance.

A difference is only accepted if it is fully explained by a known item:
  * June 2026: Rs 18,450 extra salary cost in the ledger (DQ-C01, found in Task 3, Finance to correct)
  * interest income (account 4900): M17 includes it by definition, so it is checked as a possible difference
  * interest income in revenue: the key's ledger_revenue includes account 4900, our revenue (M16, accounts 4001-4004)
    does not. The gap must equal that month's interest exactly, and net profit must still tie.
Writes dq.finance_tieout (one row per month). If the key is missing the table is empty and the step is skipped.

Run from the repository folder (after the pipeline):   python -m pipeline.reconcile_finance
"""
import sys

import duckdb

from pipeline.config import DB_PATH, ROOT

DOC = ROOT / "docs" / "finance_tieout.md"

KEY = ROOT / "04_Validation_Vault" / "unlock_PQ-09_reconciliation_answer_key.csv"
TOLERANCE = 0.01          # rupees: rounding only
KNOWN_JUNE_POSTING = 18450.00
COLUMNS = """month DATE, key_revenue DOUBLE, our_revenue DOUBLE, diff_revenue DOUBLE, key_expense DOUBLE, our_expense DOUBLE,
             diff_expense DOUBLE, key_net_profit DOUBLE, our_net_profit DOUBLE, diff_net_profit DOUBLE, key_bank DOUBLE,
             our_bank DOUBLE, diff_bank DOUBLE, key_receivables DOUBLE, our_receivables DOUBLE, diff_receivables DOUBLE,
             status VARCHAR, explanation VARCHAR"""


def explain(row) -> tuple:
    """Return (status, explanation) for one month."""
    diffs = [row.diff_revenue, row.diff_expense, row.diff_net_profit, row.diff_bank, row.diff_receivables]
    if all(abs(d) <= TOLERANCE for d in diffs):
        return "TIES", ""
    interest = row.other_income
    revenue_gap_is_interest = interest > TOLERANCE and abs(row.diff_revenue + interest) <= TOLERANCE
    if (abs(row.diff_revenue) > TOLERANCE and not revenue_gap_is_interest) or abs(row.diff_receivables) > TOLERANCE:
        return "DIFFERENCE", "Investigate"
    june = row.month.strftime("%Y-%m") == "2026-06"
    # candidate explanations for expense and profit, on their own or together
    for posting in ([KNOWN_JUNE_POSTING] if june else []) + [0.0]:
        for inc in (interest, 0.0):
            exp_ok = abs(row.diff_expense - posting) <= TOLERANCE or abs(row.diff_expense + inc - posting) <= TOLERANCE
            profit_ok = abs(row.diff_net_profit + posting - inc) <= TOLERANCE
            if revenue_gap_is_interest and inc:
                continue      # the interest is already explained by the revenue gap, so profit must tie without it
            bank_ok = abs(row.diff_bank) <= TOLERANCE or abs(row.diff_bank + posting) <= TOLERANCE
            if exp_ok and profit_ok and bank_ok:
                why = []
                if revenue_gap_is_interest:
                    why.append(f"answer key revenue includes interest income Rs {interest:,.2f} (account 4900), ours (M16) does not")
                if posting:
                    why.append(f"Rs {posting:,.2f} June ledger posting (DQ-C01)")
                if inc:
                    why.append(f"interest income Rs {inc:,.2f} is included in our net profit (M17 definition)")
                return "EXPLAINED", " and ".join(why)
    return "DIFFERENCE", "Investigate"


def write_doc(r):
    """Keep the tie-out as a document, so the evidence lives in the repository (amounts only, no answer key file)."""
    lines = ["# Task 11 - Finance tie-out", "",
             "The README sheet has row counts but no profit figures, so our P&L, bank and receivables are tied month by month to "
             "the answer key columns `ledger_revenue`, `ledger_total_expense`, `ledger_net_profit`, `bank_closing_balance` and "
             "`receivables_closing_balance`. Differences are ours − key, in rupees. Written by `python -m pipeline.reconcile_finance`.",
             "", f"**{(r.status == 'TIES').sum()} months tie exactly, {(r.status == 'EXPLAINED').sum()} explained, "
             f"{(r.status == 'DIFFERENCE').sum()} unexplained.**", "",
             "| Month | Revenue | Net profit | Δ revenue | Δ expense | Δ profit | Δ bank | Δ receivables | Status | Why |",
             "|---|---|---|---:|---:|---:|---:|---:|---|---|"]
    for x in r.itertuples():
        lines.append(f"| {x.month:%b %Y} | {x.our_revenue:,.2f} | {x.our_net_profit:,.2f} | {x.diff_revenue + 0:,.2f} | {x.diff_expense + 0:,.2f} "
                     f"| {x.diff_net_profit + 0:,.2f} | {x.diff_bank + 0:,.2f} | {x.diff_receivables + 0:,.2f} | {x.status} | {x.explanation} |")
    DOC.write_text("\n".join(lines) + "\n")


def run(db_path=DB_PATH) -> bool:
    con = duckdb.connect(str(db_path))
    con.execute("CREATE SCHEMA IF NOT EXISTS dq")
    con.execute(f"CREATE OR REPLACE TABLE dq.finance_tieout ({COLUMNS})")
    if not KEY.exists():
        print(f"Answer key not found ({KEY.relative_to(ROOT)}). Copy the vault folder from the kit to tie out.")
        con.close()
        return True     # not a pipeline failure: the key is local-only by design

    closing = """
        WITH m AS (SELECT DISTINCT posting_period, strptime(posting_period, '%Y-%m')::DATE AS month FROM wh.fact_ledger)
        SELECT m.month,
               (SELECT SUM(signed_amount_debit_positive) FROM wh.fact_ledger l
                WHERE l.account_code = 1001 AND l.posting_period <= m.posting_period) AS our_bank,
               (SELECT SUM(signed_amount_debit_positive) FROM wh.fact_ledger l
                WHERE l.account_code = 1100 AND l.posting_period <= m.posting_period) AS our_receivables
        FROM m"""
    r = con.execute(f"""
        WITH k AS (SELECT * FROM read_csv_auto('{KEY.as_posix()}', header = true)), c AS ({closing})
        SELECT k.month::DATE AS month,
               ROUND(k.ledger_revenue, 2) AS key_revenue, p.revenue AS our_revenue,
               ROUND(p.revenue - k.ledger_revenue, 2) AS diff_revenue,
               ROUND(k.ledger_total_expense, 2) AS key_expense, p.total_expense AS our_expense,
               ROUND(p.total_expense - k.ledger_total_expense, 2) AS diff_expense,
               ROUND(k.ledger_net_profit, 2) AS key_net_profit, p.net_profit AS our_net_profit,
               ROUND(p.net_profit - k.ledger_net_profit, 2) AS diff_net_profit,
               ROUND(k.bank_closing_balance, 2) AS key_bank, ROUND(c.our_bank, 2) AS our_bank,
               ROUND(c.our_bank - k.bank_closing_balance, 2) AS diff_bank,
               ROUND(k.receivables_closing_balance, 2) AS key_receivables, ROUND(c.our_receivables, 2) AS our_receivables,
               ROUND(c.our_receivables - k.receivables_closing_balance, 2) AS diff_receivables,
               p.other_income
        FROM k LEFT JOIN metrics.t11_pnl_month p ON p.month = k.month::DATE
        LEFT JOIN c ON c.month = k.month::DATE ORDER BY 1""").df()
    labels = [explain(x) for x in r.itertuples()]
    r["status"] = [s for s, _ in labels]
    r["explanation"] = [e for _, e in labels]
    r = r.drop(columns="other_income")
    con.register("r_df", r)
    con.execute("INSERT INTO dq.finance_tieout SELECT * FROM r_df")
    print("FINANCE TIE-OUT (ours - answer key, per month)")
    print(r[["month", "diff_revenue", "diff_expense", "diff_net_profit", "diff_bank", "diff_receivables",
             "status", "explanation"]].to_string(index=False))
    bad = int((r.status == "DIFFERENCE").sum())
    print(f"\nFinance: {(r.status == 'TIES').sum()} months tie, {(r.status == 'EXPLAINED').sum()} explained, {bad} unexplained.")
    con.close()
    write_doc(r)
    return bad == 0


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
