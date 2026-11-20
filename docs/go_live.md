# Going live (Task 17): hosting, data, secrets, refresh, deploy

| | |
|---|---|
| **Live dashboard** | [pulseiq-zenith.streamlit.app](https://pulseiq-zenith.streamlit.app) (public, no sign-in needed; KPI explorer sign-in for the demo roles) |
| **Live Metrics API** (Task 19) | [pulseiq-metrics-api-fqfz.onrender.com](https://pulseiq-metrics-api-fqfz.onrender.com) (docs at [/docs](https://pulseiq-metrics-api-fqfz.onrender.com/docs), health at [/health](https://pulseiq-metrics-api-fqfz.onrender.com/health)) |
| **Code** | private repository `abhishekhegdekar/pulseiq` (company); the dashboard and API are public, the code is not |

## 1. Hosting options compared (checked 18 Nov 2026)

| Option | Free limits | Data size | Sleeping | Price to stay awake | Fits PulseIQ? |
|---|---|---|---|---|---|
| **Streamlit Community Cloud** | Unlimited public apps, 1 private app; about 1 GB memory per app | Files come from the GitHub repo (GitHub blocks files over 100 MB; course limit 200 MB) | Sleeps after 12 hours without visitors; the next visitor wakes it (about a minute) | No paid plan (Snowflake's hosted Streamlit is the paid route) | **Yes**: runs our Streamlit app as it is, deploys from a private repo, public link, secret store |
| Render (free web service) | 750 instance hours a month per workspace | Repo files; disk is wiped on restart | Spins down after 15 minutes idle; about a minute to wake | From $7 a month for an always-on instance | Yes for the **API** (FastAPI); possible for Streamlit but sleeps far more often |
| Hugging Face Spaces | CPU Basic 2 vCPU / 16 GB, but running Streamlit or Docker now needs a paid plan; static spaces stay free | Repo files, 50 GB disk | Free hardware sleeps after about 48 hours | From about $0.03 an hour (CPU upgrade) | No: not free any more for an app with a server |
| Tableau Public / Power BI publish to web | Free; Tableau Public 10 GB storage, 15 million rows per source | Extracts uploaded from the desktop app | Never sleeps | Free | No: would mean rebuilding every page by hand, no Python checks, no code-defined privacy rules, and Tableau Public refreshes automatically only from Google Sheets |
| Metabase / Superset on a small VPS | None (pay for the server) | Any | Never | About $5-12 a month for a VPS, plus maintenance | Possible, but most work and the most to keep secure |

**Choice: Streamlit Community Cloud for the dashboard, Render (free) for the API, both deployed from the same
GitHub repository.** The dashboard is already a Streamlit app, so it goes live without rewriting a page; Community
Cloud deploys from a private repository and still gives a public link; its secret store holds the sign-in hashes.
Streamlit Cloud cannot run a second web service, so the FastAPI service goes to Render, which also deploys from the
same repository (`render.yaml`).

**The paid-plan question.** Both free hosts sleep: the dashboard after 12 quiet hours, the API after 15 minutes. For a
training project with occasional visitors a one-minute wake-up is acceptable, so I stay on the free plans. If real
managers used PulseIQ every morning, a wait would hurt them, and the normal business choice would be a small paid
plan: Render's always-on instance from $7 a month for the API, and for the dashboard either Snowflake's hosted
Streamlit or the same Streamlit app on a paid always-on instance.

## 2. What is published and what is left out (the 200 MB question)

The platform limit was never the deciding factor; privacy was. The live site and API read **only** the public
release in `data/published/` (`python -m pipeline.publish`):

| Published (86 files, about 0.66 MB, 0.3% of 200 MB) | Left out |
|---|---|
| Every governed metric view (`metrics.*`): aggregates with small groups hidden | Raw CSVs (7.3 MB), `raw`, `staging`, `wh`, `clean`, `quarantine`: one row per person, payslip, invoice |
| The latest quality-check summary (`dq.v_dq_latest`, without example ids) | The 63 MB warehouse file |
| Freshness views (`t16_report_stamp`, `t16_feed_freshness`) and the explorer table | `dq.dq_exceptions` (ids of bad records) and everything built from the course answer keys |
| | Legal & Compliance in department views, so Executive Office (1 person) cannot be worked out by subtraction (see docs/privacy_break_it.md) |

Even if the limit were 2 MB we would publish the same thing: the dashboard needs aggregates, never rows. If one day the
release did grow past the limit, the order to cut would be: older months of the 2020-2024 history first, then
detail views no page uses; never the privacy rules.

## 3. Settings and secrets

* Nothing secret is in the repository: `.env` and `.streamlit/secrets.toml` are in `.gitignore`.
* `.streamlit/secrets.toml.example` lists every setting; the real values live only in the platform's secret store.
* Streamlit Cloud secrets: `PULSEIQ_DATA_SOURCE = "published"` and the `[auth]` password hashes for the four demo
  users (made with `python -m dashboard.auth`; the passwords themselves are stored nowhere).
* Render environment: `PULSEIQ_DATA_SOURCE=published`, `PYTHON_VERSION=3.12.13` (in `render.yaml`).

## 4. Scheduled refresh

`.github/workflows/refresh_data.yml` runs **every day at 06:15 India time (00:45 UTC)**, after every merge to main
that changes data, SQL or pipeline code, and on demand. It rebuilds the warehouse from the repository's CSV files,
stops if a BLOCK-level quality check fails (the site keeps the last good data), writes the release, **attacks it
with the privacy tests**, and commits `data/published/` only if the content really changed. Both hosts redeploy on
that commit by themselves. The dashboard sidebar and the API's `/freshness` show the cut-off and load time.

## 5. Deploy steps (done once)

**Dashboard (Streamlit Community Cloud)**
1. share.streamlit.io → sign in with GitHub → allow access to the private repository.
2. Create app → repository `abhishekhegdekar/pulseiq`, branch `main`, main file `app.py`.
3. Advanced settings → Python **3.12** → Secrets: paste the filled-in `secrets.toml.example`.
4. Deploy → Settings → Sharing → **make the app public** (apps from private repositories start private).

**API (Render)**
1. render.com → sign in with GitHub → allow access to the repository.
2. New → Blueprint → pick the repository → Render reads `render.yaml` → Apply.
3. Wait for the first deploy; open `https://<service>.onrender.com/health`.

**After both:** `python -m pipeline.check_live --api https://pulseiq-metrics-api-fqfz.onrender.com --app https://pulseiq-zenith.streamlit.app` checks the live API and dashboard against the
checked warehouse and the answer keys; the result is in [docs/live_data_checks.md](live_data_checks.md).

**Deployed on 18-19 Nov 2026:** Streamlit Community Cloud (Python 3.12, secrets pasted in the app's Secrets box, sharing
set to public) and Render (Blueprint from `render.yaml`, free plan, Singapore). Both deploy from `main`.

## 6. Test as a stranger and on a phone

| Test | Result |
|---|---|
| Link opens on a phone (screenshot) | Yes, 18 Nov 2026: home page, menu and pages work on a phone browser |
| Someone who never saw PulseIQ finds the company headcount without help | Yes, 20 Nov 2026: a friend who had never seen PulseIQ opened the public link on both a phone and a laptop and found the company headcount (441) in about 10 seconds, without help |
| Link opens in a private window (not signed in) | Yes: no login wall; sidebar says "Public release"; Payroll page shows the answer-key note instead of the table; KPI explorer sign-in as admin.demo works, a wrong password is refused |
| Live API answers from the public release | Yes: `/health` returns `"source":"published"`, data cut-off 2026-09-30; `/metrics/M09?month=2026-09` = 55,519,621.87, the same as the dashboard |
| Sidebar shows the data cut-off | Yes: "Data cut-off: 30 Sep 2026 · Last loaded 18 Nov 2026 11:49 UTC · Quality checks 14 run, 0 blocking" |

The landing page puts **headcount** first in "at a glance", and the menu is grouped (Start, People, Money,
Insight), so a stranger should find it in one look.
