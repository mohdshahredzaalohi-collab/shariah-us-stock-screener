"""Run the screener pipeline in order. Stops at the first failing step.

  python run_all.py           daily: prices and market caps, screen, dashboard, WhatsApp summary, phone page
  python run_all.py --full    weekly/quarterly: also rebuild the universe, re-pull SEC filings and yfinance financials
No broker account needed: listings and prices come from public sources.
"""
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"


def step(name):
    t = time.time()
    print(f"\n=== {name} ===", flush=True)
    r = subprocess.run([sys.executable, str(HERE / name)], cwd=str(HERE))
    if r.returncode != 0:
        sys.exit(f"{name} failed (exit {r.returncode})")
    print(f"--- {name} done in {time.time() - t:.0f}s", flush=True)


def main():
    full = "--full" in sys.argv
    if full:
        step("build_universe.py")
        (DATA / "sec_repull.json").unlink(missing_ok=True)  # our own cache, rebuilt next step
        step("fetch_sec.py")
    step("fetch_market.py")
    if full:
        step("fetch_yf_debt.py")
    step("screen.py")
    step("build_dashboard.py")
    step("build_lookup.py")


if __name__ == "__main__":
    main()
