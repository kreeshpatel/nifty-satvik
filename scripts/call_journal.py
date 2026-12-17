"""Call journal: grade every closed issued call once, when it closes (swing desk step 2, design module 9).

REPORT-ONLY. It never changes a call, an exit, a stop, a size or any live record. It reads results/issued_calls.json
and appends one entry per EXITED call to results/call_journal.json. An entry, once written, is never rewritten: if the
record later restates that call, the run notes the difference and leaves the entry as graded.

The grade is the RP-06 post-trade grade, imported UNCHANGED from
pipelines/diagnostics/diag_rp06_post_trade_2026_12.grade (method: diagnostics/research/2026-12_rp06_post_trade_METHOD.md):
a 0-5 process score and the outcome split in R (market, cluster, stock, gap, slippage).

Inputs and their limits, recorded on every entry:
  * prices: the vendor download the risk scan uses (or --ohlcv <pickle>); the RP-06 anchor used the live cron pickle;
  * market: the committed Nifty Midcap 150 TRI; when it ends before the exit, the market share is cut at its last day,
    and the entry says so;
  * clusters: data/peer_clusters.parquet when present; otherwise "n/a" and the cluster share folds into the stock
    share (fail-open, lead-quant plan 2026-12-17).

Anchor (CLAUDE.md rule 4): every run compares its grades with the RP-06 per-call grades
(diagnostics/research/2026-12_rp06_post_trade/per_call.csv) for the calls in both, and reports the match.

    python scripts/call_journal.py [--ohlcv PATH] [--no-write] [--anchor-only]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics")]

ISSUED = ROOT / "results" / "issued_calls.json"
OUT = ROOT / "results" / "call_journal.json"
ANCHOR_CSV = ROOT / "diagnostics" / "research" / "2026-12_rp06_post_trade" / "per_call.csv"
ANCHOR = {"n": 22, "avg_process_score": 4.4545, "two_by_two": {"good_process|good_outcome": 1,
          "good_process|bad_outcome": 20, "bad_process|good_outcome": 0, "bad_process|bad_outcome": 1},
          "market_share_of_losses": 0.7027}
# The RP-06 write-up flagged MANAPPURAM's slippage fail in advance as a vendor back-adjustment
# (diagnostics/research/2026-12_rp06_post_trade.md:98,128); on fresh vendor prices it passes, which gives the corrected
# figures avg 4.50 and 2x2 1/21/0/0 (regrade 2026-12-17, Actions run 50145361227). Either set reproduces the anchor.
ANCHOR_KNOWN = {"MANAPPURAM:2026-09-25": {"process_score": (3, 4), "p_slippage_band": (0, 1)}}
ANCHOR_CORRECTED = {"avg_process_score": 4.5, "two_by_two": {"good_process|good_outcome": 1,
                    "good_process|bad_outcome": 21, "bad_process|good_outcome": 0, "bad_process|bad_outcome": 0}}
SCHEMA = 1
R_TOL = 0.005               # R is copied from the record, so it must match to rounding
SHARE_TOL_REL = 0.05        # CLAUDE.md rule 3: more than 5% relative is a stop-and-reconcile


def _clean(v):
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if hasattr(v, "item"):
        v = v.item()
    return round(v, 6) if isinstance(v, float) else v


def load_clusters():
    """The PIT peer clusters, or an empty frame (every call then has no peers: cluster share n/a)."""
    import diag_stop_forensics_2026_12 as F
    try:
        return F.load_clusters(), "data/peer_clusters.parquet"
    except Exception:  # noqa: BLE001 - fail-open by design
        return pd.DataFrame({"month_end": pd.to_datetime([]), "symbol": [], "cluster": []}), "n/a (file absent)"


def ready(r: dict, px: dict, tri_last) -> bool:
    """A call is graded only when its price history reaches the exit and the TRI covers the exit date."""
    df = px.get(r["ticker"])
    xd = pd.Timestamp(r["exit_date"])
    return df is not None and len(df) and df.index.max() >= xd and tri_last >= xd


def grade_calls(rows: list[dict], raw: dict, tri: pd.Series, cl) -> list[dict]:
    import diag_rp06_post_trade_2026_12 as G
    import diag_stop_forensics_2026_12 as F
    px = {t: G.norm(v) for t, v in raw.items() if v is not None and len(v)}
    pxo = F.Px({t: v for t, v in raw.items() if v is not None and len(v)}) if raw else F.Px({})
    tri_last = tri.index.max()
    out = []
    for r in rows:
        if not ready(r, px, tri_last):
            continue              # not graded now: graded on a later run, never frozen without its inputs
        g = {k: _clean(v) for k, v in G.grade(r, px, tri, cl, pxo).items()}
        notes = []
        if float(r.get("dividends_ps") or 0) > 0:
            notes.append("dividend during the hold: the vendor's opens are dividend-adjusted, so the slippage and "
                         "exit-price checks may fail on the adjustment alone")
        if not g.get("n_peers"):
            notes.append("cluster share n/a (no peers): folded into the stock share")
        g["notes"] = notes
        g["record"] = {"exit_date": str(r.get("exit_date"))[:10], "exit_price": r.get("exit_price"),
                       "exit_reason": r.get("exit_reason"), "r_multiple": r.get("r_multiple")}
        out.append(g)
    return out


def anchor_check(grades: list[dict], anchor_csv: Path = ANCHOR_CSV) -> dict:
    """Compare these grades with the RP-06 per-call grades on the calls in both. Pure."""
    try:
        a = pd.read_csv(anchor_csv)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "why": f"anchor unreadable ({type(exc).__name__})"}
    mine = {g["id"]: g for g in grades}
    both = [i for i in a["id"] if i in mine]
    diffs = []
    for _, x in a[a["id"].isin(both)].iterrows():
        g = mine[x["id"]]
        for k in ("process_score", "p_in_zone", "p_size_rule", "p_stop_honoured", "p_exit_rule", "p_slippage_band"):
            if int(x[k]) != int(g[k]):
                known = ANCHOR_KNOWN.get(x["id"], {}).get(k) == (int(x[k]), int(g[k]))
                diffs.append(f"{x['id']}: {k} anchor {int(x[k])} vs {int(g[k])}" + (" (known, flagged in advance)" if known else ""))
        if abs(float(x["R"]) - float(g["R"])) > R_TOL:
            diffs.append(f"{x['id']}: R anchor {x['R']} vs {g['R']}")
    sub = [mine[i] for i in both]
    n = len(sub)
    avg = sum(g["process_score"] for g in sub) / n if n else None
    two = {f"{'good' if gp else 'bad'}_process|{'good' if go else 'bad'}_outcome":
           sum(1 for g in sub if bool(g["good_process"]) == gp and bool(g["good_outcome"]) == go)
           for gp in (True, False) for go in (True, False)}
    los = [g for g in sub if g["R"] < 0]
    tot = sum(g["R"] for g in los)
    mkt = sum(g["R_market"] or 0.0 for g in los) / tot if tot else None
    share_ok = mkt is not None and abs(mkt / ANCHOR["market_share_of_losses"] - 1) <= SHARE_TOL_REL
    unknown = [d for d in diffs if not d.endswith("(known, flagged in advance)")]
    raw = (not diffs and two == ANCHOR["two_by_two"] and avg is not None
           and abs(avg - ANCHOR["avg_process_score"]) < 1e-3)
    corrected = (not unknown and two == ANCHOR_CORRECTED["two_by_two"] and avg is not None
                 and abs(avg - ANCHOR_CORRECTED["avg_process_score"]) < 1e-3)
    ok = n == ANCHOR["n"] and (raw or corrected)
    return {"ok": ok, "matches": "raw headline" if raw else ("corrected figures" if corrected else None),
            "market_share_ok": share_ok, "n_both": n, "avg_process_score": _clean(avg), "two_by_two": two,
            "market_share_of_losses": _clean(mkt), "anchor": ANCHOR, "per_call_differences": diffs}


def merge(doc: dict, grades: list[dict], record_rows: list[dict], run_meta: dict) -> dict:
    """Append-only: an id already in the journal is never rewritten. A record change after grading is noted."""
    entries = doc.get("entries") or {}
    added, changed = [], []
    rec = {r["id"]: r for r in record_rows}
    for g in grades:
        if g["id"] in entries:
            continue
        entries[g["id"]] = {**g, "graded_at": run_meta["run_at"], "inputs": run_meta["inputs"]}
        added.append(g["id"])
    for i, e in entries.items():
        r = rec.get(i)
        if r and (str(r.get("exit_date"))[:10] != e["record"]["exit_date"] or r.get("exit_price") != e["record"]["exit_price"]):
            changed.append(f"{i}: record now exits {str(r.get('exit_date'))[:10]} at {r.get('exit_price')}; "
                           f"graded on {e['record']['exit_date']} at {e['record']['exit_price']}")
    doc.update({"_doc": "Call journal, report-only (scripts/call_journal.py; swing desk step 2, owner 2026-12-17). "
                        "One entry per closed issued call, graded once with the RP-06 post-trade grade. Never drives "
                        "any live action.",
                "schema_version": SCHEMA, "entries": dict(sorted(entries.items())),
                "last_run": {**run_meta, "added": added, "record_changed_since_graded": changed}})
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ohlcv", default=None, help="a pickle {ticker: OHLCV}; default: vendor download")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--anchor-only", action="store_true", help="grade the anchor calls only and report the match")
    a = ap.parse_args(argv)
    import diag_stop_forensics_2026_12 as F
    ic = json.loads(ISSUED.read_text(encoding="utf-8"))
    exited = [r for r in ic["rows"] if r.get("state") == "EXITED" and r.get("exit_date") and r.get("exit_price")]
    doc = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}   # a corrupt file fails loudly
    have = set((doc.get("entries") or {}).keys())
    anchor_ids = set(pd.read_csv(ANCHOR_CSV)["id"]) if ANCHOR_CSV.exists() else set()
    todo = [r for r in exited if r["id"] in anchor_ids] if a.anchor_only else [r for r in exited if r["id"] not in have]
    # The anchor is checked whenever anchor calls are graded: on the first run (all closed calls) and on --anchor-only.
    # A later daily run grades only the new closes, so it downloads only those names.
    check = todo
    tickers = sorted({r["ticker"] for r in check})
    src = "none needed"
    raw: dict = {}
    if tickers:
        if a.ohlcv:
            raw = {t: v for t, v in pd.read_pickle(a.ohlcv).items() if t in tickers}
            src = f"pickle {a.ohlcv}"
        else:
            from nq.data.ohlcv import download_ohlcv
            start = str((min(pd.Timestamp(r["entry_date"]) for r in check) - pd.Timedelta(days=500)).date())
            try:
                raw = download_ohlcv(tickers, start=start, min_bars=1) or {}
                src = "vendor download (yfinance, as the risk scan)"
            except Exception as exc:  # noqa: BLE001 - fail-open: grades note the missing prices
                print(f"::warning::price download failed ({type(exc).__name__}: {exc})", flush=True)
                src = "unavailable"
    tri = F.load_tri()
    cl, cl_src = load_clusters()
    grades = grade_calls(check, raw, tri, cl) if check else []
    anc = anchor_check([g for g in grades if g["id"] in anchor_ids]) if anchor_ids & {g["id"] for g in grades} else None
    meta = {"run_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "issued_calls_as_of": ic.get("as_of"),
            "inputs": {"prices": src, "tri_last": str(tri.index.max().date()), "clusters": cl_src}, "anchor": anc}
    new = [g for g in grades if g["id"] not in have and not a.anchor_only]
    if anc is not None and not anc["ok"]:
        # CLAUDE.md rule 4: an anchor that does not reproduce stops the run. Nothing is appended, because an
        # append-only grade could never be redone.
        new = []
        print("::error::call journal anchor did not reproduce; nothing written", flush=True)
    doc = merge(doc, new, ic["rows"], meta)
    if anc is not None and not a.anchor_only:
        doc["anchor_check"] = {"run_at": meta["run_at"], "inputs": meta["inputs"], **anc}
    doc["last_run"]["deferred"] = sorted({r["id"] for r in check} - {g["id"] for g in grades})
    print(json.dumps({"graded_now": [g["id"] for g in new], "deferred": doc["last_run"]["deferred"],
                      "n_entries": len(doc["entries"]),
                      "anchor": anc, "inputs": meta["inputs"],
                      "record_changed_since_graded": doc["last_run"]["record_changed_since_graded"]}, indent=1))
    if not a.no_write and not a.anchor_only and (anc is None or anc["ok"]):
        tmp = OUT.with_suffix(".json.tmp")          # atomic: a half-written file never replaces the journal
        tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
