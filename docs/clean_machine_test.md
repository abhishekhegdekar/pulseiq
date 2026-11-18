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

## Run 2 - my Mac, fresh folder (macOS, Apple Silicon, Python 3.12.13)
`git clone -b task-16-report-builder ... ~/Desktop/pulseiq_clean`, then only the README steps, in a new terminal tab.

| Step (README) | Result |
|---|---|
| `python3.12 -m venv .venv`, activate | Python 3.12.13 |
| `pip install -r requirements.txt` | all pinned versions installed from ready-made macOS files |
| `python run_pipeline.py` | PIPELINE FINISHED; steps 5-7 skipped (no vault in the clone), as the README says |
| `python -m tests.test_phase3` | 23 of 23 |
| `python build_report.py` | Sep 2026 PDF (328 KB) + Excel (15 KB) |
| `streamlit run app.py` | Home and Executive scorecard load; same numbers as my working copy (14 checks, 0 blocking; 5 green, 3 no target) |
| **Total, venv to report** | **30 s** |

### What Run 2 found
| Message | What it means | Action |
|---|---|---|
| `Please replace use_container_width with width` (one per page view) | Streamlit 1.66 still accepts the old argument but says it will be removed. Pinned versions hide this today; the first Streamlit upgrade would break every page. | **Fixed:** `use_container_width=True` -> `width="stretch"` in all 12 page files (66 places); all pages re-checked. |
| `A new release of pip is available` | pip's own version notice | None: the libraries are pinned, pip itself does not change results |
| `For better performance, install the Watchdog module` | Only speeds up auto-reload while editing code | None: not needed to run the app |
| `Install the official Streamlit skills` | Advert for an add-on | None |

Nothing else was needed beyond the README: no extra installs, no manual file copies, no settings.

## Run 3 - GitHub Actions, fresh Ubuntu machine, Python 3.12
| Run | Result | Notes |
|---|---|---|
| [#1 on PR #15](https://github.com/abhishekhegdekar/pulseiq/actions/runs/44279108547) | all 8 steps green, 1 min 38 s (install 18 s, warehouse 4 s, tests 12 s, 18 packs + new-department test 40 s) | 1 notice: `ubuntu-latest` is moving to Ubuntu 26. That is an unpinned version, so both workflows were pinned to `ubuntu-24.04`. |
| [Run 3, after the pin and the width fix](https://github.com/abhishekhegdekar/pulseiq/actions/runs/44282729504) | all 8 steps green, 1 min 54 s | no notice |

The scheduled pack (`monthly_report.yml`) runs on the same kind of machine; its artifact is `pulseiq-monthly-pack`.

## Run 4 - another person (to fill in)
Who / their computer / Python version: _ _
Where they got stuck, in their words: _ _
What I changed in the README because of it: _ _
