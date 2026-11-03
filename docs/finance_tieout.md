# Task 11 - Finance tie-out

The README sheet has row counts but no profit figures, so our P&L, bank and receivables are tied month by month to the answer key columns `ledger_revenue`, `ledger_total_expense`, `ledger_net_profit`, `bank_closing_balance` and `receivables_closing_balance`. Differences are ours − key, in rupees. Written by `python -m pipeline.reconcile_finance`.

**12 months tie exactly, 6 explained, 0 unexplained.**

| Month | Revenue | Net profit | Δ revenue | Δ expense | Δ profit | Δ bank | Δ receivables | Status | Why |
|---|---|---|---:|---:|---:|---:|---:|---|---|
| Apr 2025 | 71,075,300.00 | 6,314,062.92 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| May 2025 | 60,215,000.00 | 11,834,616.98 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Jun 2025 | 70,527,700.00 | 16,354,682.65 | -177,726.00 | 0.00 | 0.00 | 0.00 | 0.00 | EXPLAINED | answer key revenue includes interest income Rs 177,726.00 (account 4900), ours (M16) does not |
| Jul 2025 | 56,760,900.00 | 4,694,101.19 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Aug 2025 | 63,105,200.00 | 12,564,116.25 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Sep 2025 | 66,995,500.00 | 11,889,828.27 | -309,626.00 | 0.00 | 0.00 | 0.00 | 0.00 | EXPLAINED | answer key revenue includes interest income Rs 309,626.00 (account 4900), ours (M16) does not |
| Oct 2025 | 68,380,100.00 | 12,648,971.58 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Nov 2025 | 63,200,000.00 | 11,267,901.80 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Dec 2025 | 66,393,200.00 | 10,373,050.74 | -266,611.00 | 0.00 | 0.00 | 0.00 | 0.00 | EXPLAINED | answer key revenue includes interest income Rs 266,611.00 (account 4900), ours (M16) does not |
| Jan 2026 | 62,791,500.00 | 9,320,718.10 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Feb 2026 | 64,840,700.00 | 12,416,707.29 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Mar 2026 | 74,883,800.00 | 15,477,354.77 | -237,672.00 | 0.00 | 0.00 | 0.00 | 0.00 | EXPLAINED | answer key revenue includes interest income Rs 237,672.00 (account 4900), ours (M16) does not |
| Apr 2026 | 83,447,700.00 | 11,447,971.50 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| May 2026 | 73,039,200.00 | 14,619,753.26 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Jun 2026 | 81,787,200.00 | 16,940,070.65 | -400,322.00 | 18,450.00 | -18,450.00 | 0.00 | 0.00 | EXPLAINED | answer key revenue includes interest income Rs 400,322.00 (account 4900), ours (M16) does not and Rs 18,450.00 June ledger posting (DQ-C01) |
| Jul 2026 | 70,034,000.00 | 9,388,603.74 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Aug 2026 | 81,459,400.00 | 22,126,646.76 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | TIES |  |
| Sep 2026 | 80,268,200.00 | 14,985,979.13 | -333,495.00 | 0.00 | 0.00 | 0.00 | 0.00 | EXPLAINED | answer key revenue includes interest income Rs 333,495.00 (account 4900), ours (M16) does not |
