"""Task 17 - Every page of the app renders without an error, from the local warehouse AND from the public release
(exactly what the live site reads). Each page is opened through app.py's menu, the way a visitor reaches it.

    python -m tests.test_pages            (after python run_pipeline.py and python -m pipeline.publish)
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RUNNER = r'''
import os, sys
from streamlit.testing.v1 import AppTest
pages = ["views/home.py"] + [f"pages/{p}" for p in sorted(os.listdir("pages")) if p.endswith(".py")]
bad = 0
for p in pages:
    at = AppTest.from_file(os.path.join(os.getcwd(), "app.py"), default_timeout=120)
    at.run()
    if p != "views/home.py":
        at.switch_page(p)
        at.run()
    if at.exception:
        bad += 1
        print(f"  FAIL  {p}: {at.exception[0].message[:200]}")
    else:
        print(f"  PASS  {p}")
print(f"RESULT {len(pages) - bad} {len(pages)}")
'''


def main() -> int:
    total_ok = True
    for src in ("published", "warehouse"):
        r = subprocess.run([sys.executable, "-c", RUNNER], cwd=ROOT, capture_output=True, text=True,
                           env=dict(os.environ, PULSEIQ_DATA_SOURCE=src))
        lines = [l for l in r.stdout.splitlines() if l.startswith(("  PASS", "  FAIL", "RESULT"))]
        res = [l for l in lines if l.startswith("RESULT")]
        ok, n = (int(x) for x in res[0].split()[1:]) if res else (0, 0)
        print(f"Data source: {src}")
        print("\n".join(l for l in lines if not l.startswith("RESULT")) or r.stderr[-1500:])
        print(f"{ok} of {n} pages render from the {src} data.\n")
        total_ok &= bool(n) and ok == n
    return 0 if total_ok else 1


if __name__ == "__main__":
    sys.exit(main())
