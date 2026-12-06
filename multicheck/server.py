"""Shariah Multi-Check: local search page that asks several Shariah screeners about one US stock.

Run:  python server.py      then open http://127.0.0.1:8765
Only listens on this computer. Results are cached for 12 hours in cache/.

Tradable rule (12/11/2026, the user's choice): a stock counts as Shariah, and the bots may trade it, when at least
ONE source says so: any of the 8 standards on the Screener screen, the SPUS Shariah ETF, or any of the 6 websites
showing green. shariah_exclude.json still blocks a stock, and the bots' liquidity filter still applies.
"""
import json, re, sys, time, webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sources  # noqa: E402

CACHE = HERE / "cache"
CACHE.mkdir(exist_ok=True)
CACHE_HOURS = 12
PORT = 8765
UNIVERSE = sources._universe()
STD_NAME = {"SP": "S&P"}


def own_screen(t):
    r = sources.screen_rows().get(t)
    if not r:
        return {"id": "ownscreen", "name": "Own screen", "url": "", "status": "grey",
                "verdict": "Not in screen", "detail": "Outside the US$500M+ universe"}
    passes = sources.own_passes(r)
    v = "Strong" if r.get("strong") else "Eligible" if r.get("eligible") else \
        f"Passes {len(passes)} of 8" if passes else "Not eligible"
    if not r.get("biz"):
        v = "Business fails"
    st = "green" if passes else "red"
    names = ", ".join(STD_NAME.get(s, s) for s in passes) or "none"
    return {"id": "ownscreen", "name": "Own screen", "url": "", "status": st, "verdict": v,
            "detail": f"Grade {r.get('grade') or '-'} · passes: {names} · data {r.get('conf')}"}


def safe(fn, t):
    try:
        return fn(t)
    except Exception as e:  # one site failing must not break the rest
        pid = fn.__name__
        name, url = sources.NAMES[pid]
        url = url.format(t=t, l=t.lower())
        if getattr(e, "code", None) == 404:
            return {"id": pid, "name": name, "url": "", "status": "grey",
                    "verdict": "Not covered", "detail": "No page for this ticker"}
        return {"id": pid, "name": name, "url": url, "status": "grey",
                "verdict": "Could not reach", "detail": str(e)[:80], "error": True}


def _json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def tradable(d):
    """May the bots trade it? Any one green source is enough; the exclusion list overrides."""
    t = d["ticker"]
    by = [p["name"] for p in d["platforms"] + d["references"] if p["status"] == "green"]
    excl = {s.upper() for s in _json(sources.BOTS / "shariah_exclude.json", {}).get("stocks", [])}
    uni = _json(sources.BOTS / "universe.json", {})
    in_list = t in {s["ticker"] for s in uni.get("stocks", [])}
    why = next((k for k, v in uni.get("dropped", {}).items() if t in v), None)
    if t in excl:
        return {"yes": False, "by": by, "why": "On your exclusion list (shariah_exclude.json)", "bots": False}
    if not by:
        return {"yes": False, "by": by, "why": "No source shows it as Shariah", "bots": in_list}
    bots = ("In today's bot list" if in_list else f"Not in today's bot list: {why}" if why
            else "Not in today's bot list yet (rebuilt each morning)")
    return {"yes": True, "by": by, "why": bots, "bots": in_list, "built": uni.get("built")}


def check(t, refresh=False, fns=None):
    """fns: a subset of sources.LIVE (the sweep drops a site that keeps failing). Partial results aren't cached."""
    fns = fns or sources.LIVE
    path = CACHE / f"{t}.json"
    if path.exists() and not refresh and time.time() - path.stat().st_mtime < CACHE_HOURS * 3600:
        out = json.loads(path.read_text(encoding="utf8"))
        out["cached"] = True
    else:
        with ThreadPoolExecutor(len(fns)) as ex:
            live = list(ex.map(lambda f: safe(f, t), fns))
        out = {
            "ticker": t,
            "name": UNIVERSE.get(t, {}).get("name", ""),
            "sector": UNIVERSE.get(t, {}).get("sector", ""),
            "checked": time.strftime("%d/%m/%Y %H:%M"),
            "platforms": live,
            "manual": [{"name": n, "url": u, "note": d} for n, u, d in sources.MANUAL],
        }
        # don't cache a result where a site failed to answer, so the next search retries it
        if fns is sources.LIVE and not any(p.get("error") for p in live):
            path.write_text(json.dumps(out, indent=1), encoding="utf8")
    # references and the tradable line are rebuilt on every call: the screen and the bot list change daily
    out["references"] = [sources.sp_funds(t, UNIVERSE), own_screen(t)]
    out["tradable"] = tradable(out)
    return out


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        b = body if isinstance(body, bytes) else body.encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            return self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if u.path == "/api/tickers":
            rows = [[s, v["name"]] for s, v in UNIVERSE.items()]
            return self._send(200, json.dumps(rows), "application/json")
        if u.path == "/api/check":
            t = (q.get("t", [""])[0]).strip().upper()
            if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", t):
                return self._send(400, json.dumps({"error": "Type a US ticker like NVDA"}), "application/json")
            return self._send(200, json.dumps(check(t, q.get("refresh") == ["1"])), "application/json")
        self._send(404, "not found", "text/plain")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"Shariah Multi-Check running at http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    srv.serve_forever()
