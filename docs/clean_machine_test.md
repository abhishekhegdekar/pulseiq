# Clean-machine test - release candidate v1.0.0-rc1 (Task 16)

**Goal:** someone who has never seen the project can follow the README and get the same result, on a computer
that has none of my files: no `.venv`, no `pulseiq.duckdb`, no `04_Validation_Vault/`, no `reports/`.

**Rule for every run:** start from `git clone` into an empty folder, follow only the README, write down every
place where I had to do something the README did not say.

## Run 1 - clean Linux container, Python 3.12 (same set-up as GitHub Actions)
| Step (README) | Result | Time |
|---|---|---|
| `git clone` into an empty folder | 95 files, no database, report or vault files in the repo | - |
| `python3.12 -m venv .venv`, activate | Python 3.12.13 | - |
| `pip install -r requirements.txt` | 45 packages, all exact versions, `pip check` clean | 25 s |
| `python run_pipeline.py` | PIPELINE FINISHED; steps 5-7 print "answer key not found" and skip (vault not committed, by design) | 4 s |
| `python -m tests.test_phase3` | 23 of 23 | 2 s |
| `streamlit run app.py` | server healthy, home page HTTP 200 | 9 s |
| `python build_report.py` | Sep 2026 PDF (328 KB) + Excel (15 KB), stamped `v1.0.0-rc1` | 3 s |
| `python -m tests.test_new_department` | 5 of 5 | 6 s |
| **Total, clone to report** | | **41 s** |

### What the clean machine found (and what I changed)
| # | Problem | Why my laptop hid it | Fix |
|---|---|---|---|
| 1 | No `requirements.txt` at the repository root; the README pointed to the kit's `05_Starter/requirements.txt`, which uses `>=` ranges and has no matplotlib | My `.venv` already had everything installed | Root `requirements.txt` with `==` for every library the code imports, plus `requirements-lock.txt` with every sub-dependency |
| 2 | `duckdb==1.5.6` has **no install file for Python 3.15 on Linux** ("No matching distribution found") | My Mac has Python 3.15 and a macOS build exists | README asks for Python 3.12; CI and hosting use 3.12; Troubleshooting row added |
| 3 | `requirements.txt` was first saved one folder above the repo, so the clone did not have it | It existed on disk, just not in the repository | Moved into the repository; the clone test is what caught it |
| 4 | Reconciliation steps need the answer keys | The vault is on my laptop | Already handled: steps 5-7 skip with a message. README now says this is expected |

## Run 2 - my Mac, fresh folder (to fill in)
| Step | Result | Notes |
|---|---|---|
| `git clone` to `~/Desktop/pulseiq_clean` | | |
| `python3.12 -m venv .venv` | | |
| `pip install -r requirements.txt` | | |
| `python run_pipeline.py` | | |
| `python -m tests.test_phase3` | | |
| `streamlit run app.py` | | |
| `python build_report.py` | | |

## Run 3 - GitHub Actions (automatic, every pull request and on the 3rd of each month)
Link to the green run: _paste here_ · Artifact: `pulseiq-monthly-pack`

## Run 4 - another person (to fill in)
Who / their computer / Python version: _ _
Where they got stuck, in their words: _ _
What I changed in the README because of it: _ _
