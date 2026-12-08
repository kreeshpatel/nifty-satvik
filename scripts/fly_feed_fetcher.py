"""Feed fetcher for the sources GitHub Actions cannot reach, run on a THROWAWAY Fly machine (owner route (iii),
2026-12-03). [UNVERIFIED]: nothing here has run on Fly. The owner's FLY_API_TOKEN does not exist yet, and NSE may
refuse data-centre addresses there too.

Design (PR body has the reasoning):
  * Option 2. The Actions job starts a throwaway machine (`fly machine run --rm`), the machine runs THIS script, and
    the script prints ONE line `FEEDS_JSON {...}` of DERIVED records to stdout. The job reads it from the machine's
    log and writes the repo. No GitHub token on Fly: Actions stays the only writer to the repo. This script reads no
    secret and prints no environment.
  * The output uses the same derived schemas the repo already commits or uses:
      tri               {index_name: [[YYYY-MM-DD, tri], ...]}       (diagnostics/research/benchmarks/tri/*.csv rows)
      results_calendar  {symbol: [{date, source}]}                    (scripts/eod_risk_scan.results_from_bm)
      corporate_actions {symbol: [{ex_date, kind, source}]}           (scripts/eod_risk_scan.ca_from_rows)
    with the source recorded on every row and a per-feed status.
  * Politeness: www hosts <= 1 request a second, archive hosts <= 2 a second; 429 / 5xx back off exponentially; a
    host answering 403 for 10 minutes is stopped for the run. BSE is the fallback for corporate actions and results
    inside the same call. It is not a TRI source: BSE does not publish Nifty TRI.

    python scripts/fly_feed_fetcher.py --date YYYY-MM-DD [--tri "NIFTY MIDCAP 150" ...]

SCOPE after the 2026-12-03 feed diagnosis: Actions reaches the archive host (bhavcopy, PR-zip bc/bm files) and
niftyindices' /BackPage/ TRI endpoint. What Actions cannot reach is www.nseindia.com (HTTP 403): the corporate-actions
listing (the CA engine's second source, the live GENUINE_MOVE release, the dividends feed) and the board-meetings API.
BSE's APIs also refused Actions. This fetcher is for those.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date, timedelta
from urllib.parse import urlparse

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
INTERVAL = {"www.nseindia.com": 1.0, "www.niftyindices.com": 1.0, "nsearchives.nseindia.com": 0.5,
            "api.bseindia.com": 1.0}
STOP_AFTER_403_S = 600
SCHEMA = 1


class HostStopped(RuntimeError):
    pass


class Polite:
    """Per-host pacing, back-off and the 10-minute 403 stop. ``clock`` and ``sleep`` are injectable for tests."""

    def __init__(self, session=None, clock=time.monotonic, sleep=time.sleep, max_tries=5):
        import requests
        self.s = session or requests.Session()
        self.clock, self.sleep, self.max_tries = clock, sleep, max_tries
        self.last: dict[str, float] = {}
        self.first_403: dict[str, float] = {}
        self.stopped: set[str] = set()

    def request(self, method, url, **kw):
        host = urlparse(url).netloc
        if host in self.stopped:
            raise HostStopped(host)
        code, r, attempt = None, None, 0
        while True:
            gap = INTERVAL.get(host, 1.0) - (self.clock() - self.last.get(host, -1e9))
            if gap > 0:
                self.sleep(gap)
            self.last[host] = self.clock()
            try:
                r = self.s.request(method, url, timeout=40, **kw)
                code = r.status_code
            except Exception:  # noqa: BLE001 - network error: back off like a 5xx
                code, r = 599, None
            if code == 403:                                  # keep backing off until 403s have lasted 10 minutes
                self.first_403.setdefault(host, self.clock())
                if self.clock() - self.first_403[host] >= STOP_AFTER_403_S:
                    self.stopped.add(host)
                    raise HostStopped(host)
            elif code < 500 and code != 429:
                self.first_403.pop(host, None)
                return r
            else:
                attempt += 1
                if attempt >= self.max_tries:                # 5xx / 429 / network: a bounded number of tries
                    return r
            self.sleep(min(2 ** (attempt + 1), 60))
        return r


# ------------------------------------------------------------------------------------------------ parsers (derived)
def _kind(subject: str) -> str:
    """The CA engine's classes, by keyword; kept minimal here because the machine image carries only this file.
    The Actions side re-classifies every row with nq.data.ca_engine.parse_announcement before use."""
    s = (subject or "").lower()
    for w, k in (("bonus", "BONUS"), ("split", "SPLIT"), ("sub-division", "SPLIT"), ("demerger", "DEMERGER"),
                 ("rights", "RIGHTS"), ("scheme", "SCHEME"), ("amalgamation", "SCHEME"), ("dividend", "DIVIDEND")):
        if w in s:
            return k
    return "NONE"


def _iso(x, fmts):
    from datetime import datetime
    for f in fmts:
        try:
            return datetime.strptime(str(x).strip(), f).date().isoformat()
        except ValueError:
            continue
    return None


def _add(out, sym, row):
    lst = out.setdefault(sym, [])
    if row not in lst:
        lst.append(row)


def fetch_tri(p: Polite, names, start: date, end: date) -> tuple[dict, dict]:
    base = "https://www.niftyindices.com"
    hdr = {"User-Agent": UA, "Referer": f"{base}/reports/historical-data", "X-Requested-With": "XMLHttpRequest",
           "Origin": base, "Content-Type": "application/json; charset=utf-8",
           "Accept": "application/json, text/javascript, */*; q=0.01"}
    out, status = {}, {}
    try:
        p.request("GET", f"{base}/reports/historical-data", headers={"User-Agent": UA})
    except HostStopped:
        return {}, {n: "stopped: niftyindices 403 for 10 minutes" for n in names}
    for n in names:
        cinfo = "{'name':'%s','startDate':'%s','endDate':'%s','indexName':'%s'}" % (
            n, start.strftime("%d-%b-%Y"), end.strftime("%d-%b-%Y"), n)
        try:
            r = p.request("POST", f"{base}/BackPage/getTotalReturnIndexString", headers=hdr,
                          data=json.dumps({"cinfo": cinfo}))
            rows = json.loads(r.text) if r is not None and r.status_code == 200 else None
            if isinstance(rows, dict) and "d" in rows:
                rows = json.loads(rows["d"])
            if not isinstance(rows, list):
                status[n] = f"HTTP {getattr(r, 'status_code', None)}: no JSON list"
                continue
            vals = sorted({(_iso(x["Date"], ("%d %b %Y",)), float(x["TotalReturnsIndex"])) for x in rows
                           if x.get("TotalReturnsIndex") not in (None, "", "-")})
            out[n] = [[d, v] for d, v in vals if d]
            status[n] = f"ok, {len(out[n])} rows"
        except HostStopped:
            status[n] = "stopped: niftyindices 403 for 10 minutes"
        except Exception as exc:  # noqa: BLE001 - a feed failure is a status, not a crash
            status[n] = f"failed: {type(exc).__name__}"
    return out, status


def fetch_nse_ca_results(p: Polite, start: date, end: date) -> tuple[dict | None, dict | None, dict]:
    www = "https://www.nseindia.com"
    a, b = start.strftime("%d-%m-%Y"), end.strftime("%d-%m-%Y")
    hdr = {"User-Agent": UA, "Accept": "application/json, text/plain, */*",
           "Referer": f"{www}/companies-listing/corporate-filings-actions"}
    st, ca, rc = {}, None, None
    try:
        p.request("GET", f"{www}/companies-listing/corporate-filings-actions", headers={"User-Agent": UA})
        r = p.request("GET", f"{www}/api/corporates-corporateActions?index=equities&from_date={a}&to_date={b}", headers=hdr)
        if r is not None and r.status_code == 200:
            ca = {}
            for x in r.json() or []:
                d = _iso(x.get("exDate"), ("%d-%b-%Y",))
                k = _kind(x.get("subject"))
                if d and k != "NONE" and x.get("symbol"):
                    _add(ca, x["symbol"].strip(), {"ex_date": d, "kind": k, "source": "nse_api_corporate_actions"})
        st["corporate_actions"] = "ok" if ca is not None else f"HTTP {getattr(r, 'status_code', None)}"
        r = p.request("GET", f"{www}/api/corporate-board-meetings?index=equities&from_date={a}&to_date={b}", headers=hdr)
        if r is not None and r.status_code == 200:
            j = r.json()
            rc = {}
            for x in (j if isinstance(j, list) else j.get("data", [])):
                d = _iso(x.get("bm_date"), ("%d-%b-%Y",))
                if d and "result" in f"{x.get('bm_purpose') or ''} {x.get('bm_desc') or ''}".lower() and x.get("bm_symbol"):
                    _add(rc, x["bm_symbol"].strip(), {"date": d, "source": "nse_api_board_meetings"})
        st["results_calendar"] = "ok" if rc is not None else f"HTTP {getattr(r, 'status_code', None)}"
    except HostStopped:
        st.setdefault("corporate_actions", "stopped: www.nseindia.com 403 for 10 minutes")
        st.setdefault("results_calendar", "stopped: www.nseindia.com 403 for 10 minutes")
    except Exception as exc:  # noqa: BLE001
        st.setdefault("corporate_actions", f"failed: {type(exc).__name__}")
        st.setdefault("results_calendar", f"failed: {type(exc).__name__}")
    return ca, rc, st


def fetch_bse_ca_results(p: Polite, start: date, end: date, scrip_to_symbol: dict | None = None):
    """BSE fallback. BSE keys by scrip code; ``scrip_to_symbol`` maps it to the NSE symbol (the Actions side supplies
    it; unmapped scrips keep their BSE short name, flagged by the source)."""
    api = "https://api.bseindia.com/BseIndiaAPI/api"
    hdr = {"User-Agent": UA, "Referer": "https://www.bseindia.com/", "Origin": "https://www.bseindia.com",
           "Accept": "application/json, text/plain, */*"}
    f0, f1 = start.strftime("%Y%m%d"), end.strftime("%Y%m%d")
    m = scrip_to_symbol or {}
    st, ca, rc = {}, None, None
    try:
        r = p.request("GET", f"{api}/DefaultData/w?Fdate={f0}&Purposecode=&TDate={f1}&ddlcategorys=E&ddlindustrys="
                             f"&scripcode=&segment=0&strSearch=S", headers=hdr)
        if r is not None and r.status_code == 200:
            ca = {}
            for x in r.json() or []:
                d = _iso(x.get("Ex_date"), ("%d %b %Y", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y"))
                k = _kind(x.get("Purpose"))
                sym = m.get(str(x.get("scrip_code")), x.get("short_name"))
                if d and k != "NONE" and sym:
                    _add(ca, str(sym).strip(), {"ex_date": d, "kind": k, "source": "bse_api_corporate_actions"})
        st["corporate_actions"] = "ok" if ca is not None else f"HTTP {getattr(r, 'status_code', None)}"
        r = p.request("GET", f"{api}/Corpforthresults/w", headers=hdr)
        if r is not None and r.status_code == 200:
            rc = {}
            for x in r.json() or []:
                d = _iso(x.get("meeting_date"), ("%d %b %Y", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y"))
                sym = m.get(str(x.get("scrip_Code") or x.get("scrip_code")), x.get("short_name"))
                if d and sym and start.isoformat() <= d <= end.isoformat():
                    _add(rc, str(sym).strip(), {"date": d, "source": "bse_api_forthcoming_results"})
        st["results_calendar"] = "ok" if rc is not None else f"HTTP {getattr(r, 'status_code', None)}"
    except HostStopped:
        st.setdefault("corporate_actions", "stopped: api.bseindia.com 403 for 10 minutes")
        st.setdefault("results_calendar", "stopped: api.bseindia.com 403 for 10 minutes")
    except Exception as exc:  # noqa: BLE001
        st.setdefault("corporate_actions", f"failed: {type(exc).__name__}")
        st.setdefault("results_calendar", f"failed: {type(exc).__name__}")
    return ca, rc, st


def run(day: date, tri_names, p: Polite | None = None, primary: dict | None = None,
        scrip_to_symbol: dict | None = None) -> dict:
    """``primary`` maps a feed to "nse" or "bse" (see stop_rule); NSE is primary unless the stop rule moved it."""
    p = p or Polite()
    primary = primary or {}
    start, end = day - timedelta(days=14), day + timedelta(days=30)
    tri, tri_st = fetch_tri(p, tri_names, day - timedelta(days=30), day)
    out = {"schema_version": SCHEMA, "date": day.isoformat(), "unverified": True, "tri": tri,
           "status": {"tri": tri_st}, "results_calendar": None, "corporate_actions": None, "used": {}}
    order = {f: (["bse", "nse"] if primary.get(f) == "bse" else ["nse", "bse"])
             for f in ("corporate_actions", "results_calendar")}
    got: dict[str, dict] = {}
    for rank in (0, 1):                                    # preferred source first; the other only for what failed
        for src in sorted({order[f][rank] for f in order if out[f] is None}):
            if src not in got:
                ca, rc, st = (fetch_nse_ca_results(p, start, end) if src == "nse"
                              else fetch_bse_ca_results(p, start, end, scrip_to_symbol))
                got[src] = {"corporate_actions": ca, "results_calendar": rc}
                out["status"][src] = st
            for f in order:
                if out[f] is None and order[f][rank] == src and got[src][f] is not None:
                    out[f], out["used"][f] = got[src][f], src
    return out


def stop_rule(history: list[dict], feed: str, days: int = 3) -> str:
    """Owner stop rule after deploy: if NSE refuses a feed on ``days`` consecutive weekday runs, BSE becomes its
    primary. ``history`` is the per-run list of {date, refused: {feed: bool}}, oldest first. Returns "bse" or "nse"."""
    runs = [h for h in history if date.fromisoformat(h["date"]).weekday() < 5]
    tail = runs[-days:]
    return "bse" if len(tail) == days and all(h.get("refused", {}).get(feed) for h in tail) else "nse"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--tri", action="append", default=[])
    ap.add_argument("--primary", default="{}", help='JSON, e.g. {"corporate_actions": "bse"}')
    a = ap.parse_args(argv)
    # TRI is reachable from Actions on niftyindices' /BackPage/ endpoint (probe run 47250120765), so it is fetched only
    # when asked for (--tri NAME), as a redundancy.
    doc = run(date.fromisoformat(a.date), a.tri,
              primary=json.loads(a.primary))
    print("FEEDS_JSON " + json.dumps(doc, separators=(",", ":"), sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
