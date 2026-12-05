"""Weekly website sweep for the "any one source" Shariah rule (12/11/2026).

Asks the 6 websites (Musaffa, Zoya, Halal Screener, Is My Stock Halal, Muslim Xchange, Halal Terminal) about
every stock on the Screener screen that our own 8 standards and SPUS do NOT already qualify. A stock that is
green on any website then joins the bots' Shariah list (bots/shariah_universe.py reads sweep.json).

Run:  python sweep.py           only the stocks not already qualified (about 1,000; roughly an hour)
      python sweep.py --all     every screened stock (about 3,000; several hours)
      python sweep.py --limit 20   a quick test

Polite by design: one stock at a time (6 sites in parallel), a pause between stocks, and a site that fails
20 times in a row is dropped for the rest of the run. If a site doesn't answer for a stock, that stock keeps its
previous verdict from that site. Progress is saved every 25 stocks, so a crash loses little.
"""
import argparse, json, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import server, sources  # noqa: E402

OUT = sources.SWEEP
PAUSE = 1.0
MAX_FAILS = 20
MYT = timezone(timedelta(hours=8))


def targets(everything):
    rows = sources.screen_rows()
    try:
        spus = set(json.load(open(sources.SCREENER_DATA / "etf_holdings.json", encoding="utf8"))["SPUS"]["tickers"])
    except (OSError, KeyError, ValueError):
        spus = set()
    return sorted(t for t, r in rows.items() if everything or not (sources.own_passes(r) or t in spus))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    todo = targets(a.all)[:a.limit] if a.limit else targets(a.all)
    prev = server._json(OUT, {}).get("rows", {})
    rows = dict(prev)
    active, fails, errors = list(sources.LIVE), {f.__name__: 0 for f in sources.LIVE}, {f.__name__: 0 for f in sources.LIVE}
    dropped = []
    started = time.time()
    print(f"Sweep: {len(todo)} stocks on {len(active)} websites", flush=True)

    def save(final=False):
        meta = {"built": datetime.now(MYT).strftime("%d/%m/%Y %H:%M"), "complete": final, "stocks": len(todo),
                "green": sum(1 for r in rows.values() if r["green"]), "errors": errors, "dropped_sites": dropped,
                "rule": "green on any website = Shariah (any one source rule, 12/11/2026)"}
        OUT.write_text(json.dumps({"meta": meta, "rows": rows}, indent=1), encoding="utf8")

    for i, t in enumerate(todo, 1):
        d = server.check(t, fns=active)
        old = prev.get(t, {}).get("status", {})
        status = {}
        for f in sources.LIVE:
            pid = f.__name__
            p = next((p for p in d["platforms"] if p["id"] == pid), None)
            if p and not p.get("error"):
                status[pid] = p["status"]
                fails[pid] = 0
            else:
                if p:  # it was asked and failed
                    errors[pid] += 1
                    fails[pid] += 1
                if pid in old:
                    status[pid] = old[pid]  # keep last week's answer rather than lose it
        green = [sources.NAMES[pid][0] for pid, s in status.items() if s == "green"]
        rows[t] = {"status": status, "green": green, "checked": datetime.now(MYT).strftime("%Y-%m-%d")}
        for f in list(active):
            if fails[f.__name__] >= MAX_FAILS:
                active.remove(f)
                dropped.append(f.__name__)
                print(f"  dropping {f.__name__}: {MAX_FAILS} failures in a row", flush=True)
        if not active:
            print("  every site is failing; stopping", flush=True)
            break
        if i % 25 == 0:
            save()
            print(f"  {i}/{len(todo)}  green so far {sum(1 for x in todo[:i] if rows[x]['green'])}  "
                  f"{(time.time() - started) / 60:.0f} min", flush=True)
        if not d.get("cached"):
            time.sleep(PAUSE)
    save(final=True)
    g = [t for t in todo if rows.get(t, {}).get("green")]
    print(f"Done: {len(g)} of {len(todo)} stocks are green on at least one website. Errors {errors}. "
          f"Dropped {dropped or 'none'}. {(time.time() - started) / 60:.0f} min", flush=True)


if __name__ == "__main__":
    main()
