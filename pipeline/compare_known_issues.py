"""Task 3 - compare what OUR checks found with the 11 planted issues (open the vault only after your checks run).

Copy 04_Validation_Vault from the kit into the repository folder (it is git-ignored), then run:
    python -m pipeline.compare_known_issues
For each planted issue it says whether we caught it, where (ETL quarantine or which DQ check), and how many
of its record ids we found.
"""
import re
import sys

import duckdb
import pandas as pd

from pipeline.config import DB_PATH, ROOT

VAULT_FILE = ROOT / "04_Validation_Vault" / "unlock_PQ-03_dq_known_issues.csv"


def main() -> int:
    if not VAULT_FILE.exists():
        print(f"Not found: {VAULT_FILE}\nCopy the kit's 04_Validation_Vault folder into the repository folder first.")
        return 1
    known = pd.read_csv(VAULT_FILE)
    con = duckdb.connect(str(DB_PATH), read_only=True)

    # where each record id was caught
    found = {}
    for check_id, rid in con.execute("SELECT check_id, record_id FROM dq.dq_exceptions").fetchall():
        found.setdefault(str(rid), set()).add(check_id)
    for (t,) in con.execute("SELECT table_name FROM duckdb_tables() WHERE schema_name = 'quarantine'").fetchall():
        first_col = con.execute(f"DESCRIBE quarantine.{t}").fetchall()[0][0]
        for (rid,) in con.execute(f"SELECT CAST({first_col} AS VARCHAR) FROM quarantine.{t}").fetchall():
            found.setdefault(rid, set()).add("ETL quarantine")
    # ledger lines are checked per month (DQ-C01), so translate line ids into their posting month
    ledger_month = dict(con.execute("SELECT line_id, posting_period FROM wh.fact_ledger").fetchall())
    con.close()

    rows = []
    for _, k in known.iterrows():
        ids = re.findall(r"[A-Z]{2,4}-[A-Z]?\d+|\b\d{6}\b", k.affected_record_ids)
        ids = [i for i in ids if not i.startswith("JE-")]            # JE-002094 is the entry, its lines follow
        where, hits = set(), 0
        for i in ids:
            key = ledger_month.get(i, i)
            if key in found:
                hits += 1
                where |= found[key]
        rows.append(dict(issue=k.issue_id, table=k.table_name, type=k.issue_type,
                         ids_found=f"{hits}/{len(ids)}", caught_by=", ".join(sorted(where)) or "-",
                         result="CAUGHT" if hits == len(ids) else ("PARTLY" if hits else "MISSED")))
    df = pd.DataFrame(rows)
    print(df.to_string(index=False))
    print(f"\n{(df.result == 'CAUGHT').sum()} of {len(df)} planted issues fully caught.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
