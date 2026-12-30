"""Pre-2019 price backfill for the rebuilt Nifty 500 universe: coverage and the 2017 crash base rate (owner 2026-12-02).

Data engineering and measurement only; no engine or study is switched to the rebuilt list (owner decision pending).

METHOD (stated before the results)
- Universe: data/nifty500_membership_rebuilt.parquet (PR #237), inclusive intervals; a ticker matches a price column
  through its `aliases` (old and new symbols).
- Prices: the exact close panel of the published L5 panel (`pipelines/build/build_risk_features.market()`: vendor
  ohlcv.pkl + ohlcv_backfill.pkl, cleaned, on its own sessions), plus NSE archive bhavcopy closes 2016-01..2018-12
  (series EQ, else BE; `nq.data.bhavcopy`, legacy cm files) for every rebuilt 2016-18 member that has NO vendor close
  at all in 2016-18. A partial vendor series is left as it is, so unadjusted exchange closes are never spliced onto an
  adjusted vendor series. Vendor values are never overwritten.
- Corporate actions (owner 2026-12-02): bhavcopy closes are UNADJUSTED. Every backfilled series is run through the
  corporate-action engine's own decision rule, `nq.data.ca_engine.decide` (provisional OFF, as live): the ex-date
  gap open / previous close from the bhavcopy, the NSE corporate-actions listing (2016-01..2018-12) and the exchange
  bc files of the same window. Each AUTO_APPLY share-count event (bonus, split, consolidation) back-adjusts the
  series: every close before the ex-date x the engine's price factor. HOLD decisions whose ex-date open is 20% or
  more below the previous close (share-count sized; the engine also HOLDs ordinary >2% AGM-day gaps) are listed
  `unresolved`.
- Coverage: member-weeks = (member, Friday) pairs 2017-01..2018-12 (Fridays = last session of each W-FRI week,
  `nq.data.risk_features.fridays`); covered = the panel has a close that Friday. Adjustment does not change coverage.
- 2017 crash base rate: the L5 label (`nq.data.risk_features.crash_label`, 63-session stock-specific path
  cumprod(1 + r - beta126 x r_EW) - 1 <= -25%) on the 52 Fridays of 2017; r_EW and beta use the same member mask.
  Reported (a) before adjustment, (b) after adjustment, (c) after adjustment with `unresolved` names excluded.
  The current-file run on the untouched inputs must reproduce 5.99% first (anchor).
- Dependence: weekly labels overlap (63-session paths); no test statistic is computed from them.

    python pipelines/diagnostics/membership_rebuild_backfill.py [--bhavcopy PATH]
Writes diagnostics/research/explore/2026-12-02_membership_rebuild_backfill.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "pipelines" / "build")]
from nq.data import ca_engine as E  # noqa: E402
from nq.data import risk_features as RF  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "explore" / "2026-12-02_membership_rebuild_backfill.json"
REBUILT = ROOT / "data" / "nifty500_membership_rebuilt.parquet"
ANCHOR = 5.99
W0, W1 = "2016-01-01", "2018-12-31"
SHARE_KINDS = ("BONUS", "SPLIT", "CONSOLIDATION")
UNRESOLVED_GAP = 0.80   # a HOLD counts as unresolved only on an opening drop of 20% or more (share-count sized)


def _bhav(path: Path) -> pd.DataFrame:
    b = pd.read_parquet(path)
    b["date"] = pd.to_datetime(b["date"])
    b = b[(b["date"] >= W0) & (b["date"] <= W1) & b["series"].isin(["EQ", "BE"])]
    return b.sort_values(["symbol", "date", "series"]).drop_duplicates(["symbol", "date"], keep="first")


def _rate(mem: pd.DataFrame, cl: pd.DataFrame, d17) -> dict:
    pf = RF.price_features(cl, cl * 0 + 1, mem, d17)
    beta = pf["beta126"].unstack("symbol").reindex(index=d17, columns=cl.columns)
    lab = RF.crash_label(cl, mem, beta, d17)["label_crash"].dropna()
    return {"rows": int(len(lab)), "positives": int(lab.sum()), "base_rate_pct": round(100 * float(lab.mean()), 2)}


def _ca_decisions(bh: pd.DataFrame, names: set) -> tuple[list, dict]:
    import re

    def _clean(rs):   # NSE subjects with a doubled decimal point ("Rs 0..30") crash ca_engine.parse_announcement
        return [dict(x, subject=re.sub(r"\.{2,}", ".", str(x.get("subject", "")))) for x in rs]
    rows, ok1, n1 = E.fetch_announcements(W0, W1)
    ann = E.announcements_frame(_clean(rows), E.load_symbol_changes())
    rows2, ok2, n2 = E.fetch_bc_file(W0, W1)
    ann2 = E.announcements_frame(_clean(rows2))
    decs = E.decide(names, bh[bh["symbol"].isin(names)], ann, ann_reachable=ok1 or ok2, ann2=ann2,
                    since=W0, provisional=False)
    return decs, {"nse_listing": f"{'ok' if ok1 else 'unreachable'}, {n1}", "bc_files": f"{'ok' if ok2 else 'unreachable'}, {n2}"}


def _col(row, cols) -> str | None:
    als = [row.ticker] + [x for x in str(row.aliases).split("|") if x and x != row.ticker]
    return next((x for x in als if x in cols), None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bhavcopy", default=str(ROOT / "data" / "bhavcopy.parquet"))
    a = ap.parse_args(argv)
    from build_risk_features import market
    close, _vol, member_cur = market()
    fr = RF.fridays(close.index[close.index >= "2017-01-01"])
    d17 = fr[(fr >= "2017-01-01") & (fr <= "2017-12-31")]
    w = fr[(fr >= "2017-01-01") & (fr <= "2018-12-31")]
    cur = _rate(member_cur, close, d17)                     # ANCHOR first, on the untouched published inputs
    anchor_ok = cur["base_rate_pct"] == ANCHOR

    sessions = close.index
    inwin = (sessions >= pd.Timestamp(W0)) & (sessions <= pd.Timestamp(W1))
    r = pd.read_parquet(REBUILT)
    r["from_date"], r["to_date"] = pd.to_datetime(r["from_date"]), pd.to_datetime(r["to_date"])
    bh = _bhav(Path(a.bhavcopy))
    by_sym = {s: g.set_index("date") for s, g in bh.groupby("symbol")}

    win = r[(r["to_date"] >= W0) & (r["from_date"] <= W1)]
    fills: dict[str, tuple[pd.Series, list[str]]] = {}      # key -> (unadjusted close series, bhav symbols used)
    member_weeks = covered_before = 0
    still_missing = []
    for row in win.itertuples():
        als = [row.ticker] + [x for x in str(row.aliases).split("|") if x and x != row.ticker]
        col = _col(row, close.columns)
        live = (w >= row.from_date) & (w <= row.to_date)
        member_weeks += int(live.sum())
        covered_before += int((close[col].reindex(w).notna() & live).sum()) if col else 0
        key = col or row.ticker
        if key in fills or (col is not None and not close[col][inwin].isna().all()):
            continue
        used = [x for x in als if x in by_sym]
        if not used:
            if live.any():
                still_missing.append(row.ticker)
            continue
        b = pd.concat([by_sym[x] for x in used]).sort_index()
        b = b[~b.index.duplicated(keep="first")]
        s = b["close"].reindex(sessions).where(inwin)
        if s.notna().any():
            fills[key] = (s, used)
        elif live.any():
            still_missing.append(row.ticker)

    # corporate actions on the backfilled series, by the engine's own rule
    sym_to_key = {u: k for k, (_s, used) in fills.items() for u in used}
    decs, reach = _ca_decisions(bh, set(sym_to_key))
    applied, unresolved = [], []
    adj = {k: s.copy() for k, (s, _u) in fills.items()}
    for d in decs:
        k = sym_to_key.get(d.symbol)
        if k is None:
            continue
        day = pd.Timestamp(d.date)
        if d.rule == "AUTO_APPLY" and d.classification in SHARE_KINDS and d.factor:
            adj[k] = adj[k].where(adj[k].index >= day, adj[k] * float(d.factor))
            applied.append({"key": k, "symbol": d.symbol, "date": d.date, "kind": d.classification,
                            "factor": d.factor, "ratio": d.ratio})
        elif d.rule == "HOLD" and ((d.sources or {}).get("exchange_gap") or 1.0) <= UNRESOLVED_GAP:
            unresolved.append({"key": k, "symbol": d.symbol, "date": d.date,
                               "gap": (d.sources or {}).get("exchange_gap"), "note": d.note})

    def panel(series: dict) -> pd.DataFrame:
        cl = close.copy()
        extra = {}
        for k, s in series.items():
            if k in cl.columns:
                cl[k] = cl[k].where(cl[k].notna(), s)
            else:
                extra[k] = s
        return pd.concat([cl, pd.DataFrame(extra, index=sessions)], axis=1) if extra else cl

    cl_raw, cl_adj = panel({k: s for k, (s, _u) in fills.items()}), panel(adj)
    member = pd.DataFrame(False, index=sessions, columns=cl_raw.columns)
    for row in r.itertuples():
        col = _col(row, cl_raw.columns)
        if col is not None:
            member.loc[row.from_date:row.to_date, col] = True
    covered_after = 0
    for row in win.itertuples():
        col = _col(row, cl_raw.columns)
        if col is not None:
            live = (w >= row.from_date) & (w <= row.to_date)
            covered_after += int((cl_raw[col].reindex(w).notna() & live).sum())
    excl = member.copy()
    for u in {x["key"] for x in unresolved}:
        if u in excl.columns:
            excl[u] = False
    mc = member_cur.reindex(columns=cl_raw.columns, fill_value=False)
    res = {
        "method": __doc__,
        "anchor_current_file_2017": cur, "anchor_reproduced": bool(anchor_ok),
        "coverage_2017_2018_member_weeks": {
            "member_weeks": member_weeks, "covered_before": covered_before, "covered_after": covered_after,
            "pct_before": round(100 * covered_before / member_weeks, 2),
            "pct_after": round(100 * covered_after / member_weeks, 2)},
        "backfilled_series": len(fills),
        "backfilled_sessions": int(sum(int(s.notna().sum()) for s, _u in fills.values())),
        "still_missing_members": sorted(set(still_missing)),
        "ca_sources": reach,
        "ca_applied": applied, "ca_unresolved": unresolved,
        "crash_base_rate_2017": {
            "current_file_on_backfilled_unadjusted_prices": _rate(mc, cl_raw, d17),
            "rebuilt_before_adjustment": _rate(member, cl_raw, d17),
            "rebuilt_after_adjustment": _rate(member, cl_adj, d17),
            "rebuilt_after_adjustment_excl_unresolved": _rate(excl, cl_adj, d17),
        },
    }
    OUT.write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("method", "ca_applied", "ca_unresolved")},
                     indent=1, default=str))
    print(f"ca applied {len(applied)}: {[(x['key'], x['date'], x['ratio']) for x in applied][:25]}")
    print(f"ca unresolved {len(unresolved)}: {[(x['key'], x['date'], x['gap']) for x in unresolved][:25]}")
    return 0 if anchor_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
