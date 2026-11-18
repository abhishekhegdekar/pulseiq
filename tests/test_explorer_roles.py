"""Task 18 - Different roles see different data, checked by actually using the explorer page in a test browser
(Streamlit AppTest): sign in as each demo user, read what the page offers, and try to get around the rules.

Run from the repository folder:   python -m tests.test_explorer_roles
Uses throw-away passwords made inside the test; the real ones live only in the host's secret store.
"""
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

from dashboard import auth

ROOT = Path(__file__).resolve().parents[1]
PAGE = str(ROOT / "pages" / "12_KPI_Explorer.py")
PW = {u: f"test-only-{u}-pw" for u in ["admin.demo", "hr.demo", "manager.demo", "exec.demo"]}
HASHES = {u: auth.make_hash(p, iterations=1000) for u, p in PW.items()}
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))


def page(query=None, signin=None, password=None):
    at = AppTest.from_file(PAGE, default_timeout=90)
    at.secrets["auth"] = HASHES
    if query:
        at.query_params.update(query)
    at.run()
    if signin:
        user_box = [s for s in at.selectbox if s.label == "User"][0]
        user_box.set_value(signin)
        [t for t in at.text_input if t.label == "Password"][0].input(password or PW[signin])
        [b for b in at.button if b.label == "Sign in"][0].click()
        at.run()
    return at


def options(at, label):
    box = [s for s in at.selectbox if s.label.startswith(label)]
    return list(box[0].options) if box else []


def radio_opts(at, label="Level"):
    r = [x for x in at.radio if x.label == label]
    return list(r[0].options) if r else []


def tables_text(at):
    return " ".join(str(df.value.to_string()) for df in at.dataframe)


# 1. guest: company level only, every metric family
at = page()
check("Guest: only the Company level", radio_opts(at) == ["Company"], radio_opts(at))
check("Guest: 9 metrics at company level", len(options(at, "Metric")) == 9, len(options(at, "Metric")))
check("Guest: no exception", not at.exception)

# 2. wrong password stays guest
at = page(signin="admin.demo", password="wrong-password-123")
check("Wrong password: still guest, error shown", radio_opts(at) == ["Company"] and any("Wrong user or password" in e.value for e in at.error))

# 3. executive
at = page(signin="exec.demo")
check("Executive: only the Company level", radio_opts(at) == ["Company"], radio_opts(at))

# 4. manager: own team only, no pay metrics
at = page(signin="manager.demo")
mets = options(at, "Metric")
check("Manager: no pay metrics (M09/M10/M11)", not any(m in mets for m in ["M09", "M10", "M11"]), mets)
check("Manager: only the Team level", radio_opts(at) == ["Team"], radio_opts(at))
check("Manager: only own department in the list", options(at, "Department") == ["Data & AI"], options(at, "Department"))
check("Manager: only own team (ML Services)", options(at, "Team trend") == ["ML Services"], options(at, "Team trend"))
txt = tables_text(at)
check("Manager: no other team appears anywhere", "Data Platform" not in txt and "Analytics & BI" not in txt, txt[:200])

# 5. HR: pay by team only in own department (Human Resources, D07)
at = page(signin="hr.demo", query={"metric": "M09", "level": "Team"})
check("HR pay: Company, Department and Team levels", radio_opts(at) == ["Company", "Department", "Team"], radio_opts(at))
check("HR pay at team level: only own department", options(at, "Department") == ["Human Resources"], options(at, "Department"))
at = page(signin="hr.demo", query={"metric": "M01", "level": "Team"})
check("HR people metrics at team level: all departments", len(options(at, "Department")) >= 9, options(at, "Department"))

# 6. admin: everything
at = page(signin="admin.demo", query={"metric": "M09", "level": "Team", "dept": "D01"})
check("Admin pay at team level: all departments", len(options(at, "Department")) >= 9, options(at, "Department"))
txt = tables_text(at)
check("Admin: Engineering teams visible", "Platform Core" in txt, txt[:120])

# 7. try to break it: a bookmark asking for more than the role allows
at = page(query={"metric": "M09", "level": "Team", "dept": "D02", "team": "T07"})
check("Guest with a team-level pay link: falls back to Company level", radio_opts(at) == ["Company"] and
      [r for r in at.radio if r.label == "Level"][0].value == "Company")
check("Guest with that link: no team rows shown", "Design Systems" not in tables_text(at) and "Product Squad" not in tables_text(at))
at = page(signin="manager.demo", query={"metric": "M09", "level": "Department"})
check("Manager with a pay link: pay metric not offered", "M09" not in options(at, "Metric"))

# 8. small groups: the 1-person 'not in a team' group in Product & Design and its protector are hidden
at = page(signin="admin.demo", query={"metric": "M09", "level": "Team", "dept": "D02"})
txt = tables_text(at)
check("Product & Design team level: small group and its protector hidden",
      "Hidden: fewer than 5" in txt and "Hidden: protects a smaller hidden group" in txt, txt[:300])

if __name__ == "__main__":
    for name, ok, detail in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   -> {detail}"))
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed} of {len(results)} role checks passed.")
    sys.exit(0 if passed == len(results) else 1)
