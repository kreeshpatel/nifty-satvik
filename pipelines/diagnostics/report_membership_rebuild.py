"""MEASUREMENT (data engineering, roadmap System 1 P1 "PIT membership rebuild"): reports on the rebuilt NIFTY 500
membership file. Computes no strategy result, runs no trial, spends no multiplicity. Nothing here switches any engine,
study, config or test to the rebuilt file.

INPUTS   data/nifty500_membership_rebuilt.parquet (pipelines/build/build_nifty500_membership_rebuilt.py)
         data/nifty500_membership.csv (the file the engine reads today, "current")
         data/ohlcv.pkl + data/ohlcv_backfill.pkl (the engine's price cache); C:/ns-ca/data/bhavcopy.parquet (NSE
         bhavcopy 2019-01..; optional, used only for the price-data check)
WINDOW   month-ends 2017-01-31 .. 2026-11-30.

DEFINITIONS (file:line refers to this file)
  member at date d      from_date <= d <= to_date (inclusive, the nq.data.membership convention)       -> _members
  current ticker        each current-file ticker is mapped through the same NSE rename chain the rebuild uses, so a
                        rename is never counted as a difference                                        -> current()
  monthly diff          per month-end: only_rebuilt = R - C, only_current = C - R                      -> monthly()
  agreement rate        per month-end |R & C| / |R|; reported as the mean and min over 2019-01..        -> monthly()
  member-months changed 2017-01..2018-12: sum over month-ends of |R - C| + |C - R| (and each half)      -> main()
  exits per year        resolved drop events by calendar year of the effective date                     -> main()
  leaver without price  a ticker with an interval that ends before the last month-end, with no price row under any
                        alias in ohlcv.pkl, ohlcv_backfill.pkl or bhavcopy inside any of its membership intervals
                                                                                                        -> leavers()
  2017 crash base rate  the L5 label of nq/data/risk_features.py (crash_label, label = 1 if the 63-session
                        beta-hedged path vs the EW-member return reaches -25%), on the Fridays of 2017, computed with the
                        member mask of each file. The current-file run must reproduce the published 5.99%
                        (diagnostics/research/explore/2026-11-21_risk_features.json, label.base_rate_pct_by_year.2017)
                        before the rebuilt number is reported.                                           -> crash()

    python pipelines/diagnostics/report_membership_rebuild.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "pipelines" / "build")]
import build_nifty500_membership_rebuilt as B  # noqa: E402

EXPLORE = ROOT / "diagnostics" / "research" / "explore"
OUT_JSON = EXPLORE / "2026-11-30_membership_rebuild_report.json"
OUT_DIFF = EXPLORE / "2026-11-30_membership_rebuild_monthly_diff.csv"
OUT_LEAVERS = EXPLORE / "2026-11-30_membership_rebuild_leavers_no_price.csv"
OUT_SYMS = EXPLORE / "2026-11-30_membership_rebuild_symbol_check.csv"
BHAV = Path(r"C:/ns-ca/data/bhavcopy.parquet")
MONTH_ENDS = pd.date_range("2017-01-31", "2026-11-30", freq="ME")
ANCHOR_5_99 = 5.99


def rebuilt() -> pd.DataFrame:
    r = pd.read_parquet(B.OUT)
    r["from_date"], r["to_date"] = pd.to_datetime(r.from_date), pd.to_datetime(r.to_date)
    return r


def current(rn: pd.DataFrame) -> pd.DataFrame:
    c = pd.read_csv(ROOT / "data" / "nifty500_membership.csv", parse_dates=["from_date", "to_date"])
    c["ticker_raw"] = c["ticker"]
    c["ticker"] = [B.to_current(t, d, rn) for t, d in zip(c.ticker, c.from_date)]
    return c


def _members(df: pd.DataFrame, d: pd.Timestamp) -> set[str]:
    return set(df.ticker[(df.from_date <= d) & (df.to_date >= d)])


def monthly(r: pd.DataFrame, c: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for d in MONTH_ENDS:
        R, C = _members(r, d), _members(c, d)
        rows.append({"month_end": d.date(), "n_rebuilt": len(R), "n_current": len(C), "n_both": len(R & C),
                     "n_only_rebuilt": len(R - C), "n_only_current": len(C - R),
                     "agreement_rate": round(len(R & C) / len(R), 4) if R else np.nan,
                     "only_rebuilt": " ".join(sorted(R - C)), "only_current": " ".join(sorted(C - R))})
    return pd.DataFrame(rows)


def price_index() -> tuple[dict[str, pd.DatetimeIndex], str]:
    d = dict(pd.read_pickle(ROOT / "data" / "ohlcv_backfill.pkl"))
    d.update(pd.read_pickle(ROOT / "data" / "ohlcv.pkl"))
    idx = {k: pd.DatetimeIndex(v.index) for k, v in d.items()}
    src = "ohlcv.pkl+ohlcv_backfill.pkl"
    if BHAV.exists():
        b = pd.read_parquet(BHAV, columns=["date", "symbol"])
        for s, g in b.groupby("symbol"):
            idx[s] = idx[s].union(pd.DatetimeIndex(g.date)) if s in idx else pd.DatetimeIndex(g.date).sort_values()
        src += "+bhavcopy(2019-01..)"
    return idx, src


def leavers(r: pd.DataFrame, idx: dict) -> pd.DataFrame:
    left = set(r.ticker[r.to_date < MONTH_ENDS[-1]])
    rows = []
    for t in sorted(left):
        g = r[r.ticker == t]
        als = g.aliases.iloc[0].split("|")
        has = False
        for a in als:
            ix = idx.get(a)
            if ix is None:
                continue
            for f, to in zip(g.from_date, g.to_date):
                if ((ix >= f) & (ix <= to)).any():
                    has = True
                    break
            if has:
                break
        if not has:
            rows.append({"ticker": t, "aliases": "|".join(als), "intervals": "; ".join(
                f"{f.date()}..{to.date()}" for f, to in zip(g.from_date, g.to_date)),
                "any_alias_in_any_source": any(a in idx for a in als)})
    return pd.DataFrame(rows, columns=["ticker", "aliases", "intervals", "any_alias_in_any_source"])


def symbol_check(idx: dict, rn: pd.DataFrame) -> pd.DataFrame:
    e = pd.read_csv(B.EVENTS)
    known = set(idx) | set(rn.old) | set(rn.new) | set(pd.read_csv(ROOT / "data" / "nifty500_membership.csv").ticker) \
        | set(B.anchor_symbols())
    s = e.groupby("symbol_raw").agg(events=("action", "size"), first=("effective", "min"), files=("file", "nunique"))
    s["known"] = s.index.isin(known)
    return s.reset_index()


# --------------------------------------------------------------------------------------------------- crash label
def crash(r: pd.DataFrame, rn: pd.DataFrame) -> dict:
    from build_risk_features import market  # the exact inputs of the published L5 panel
    from nq.data import risk_features as RF
    close, _vol, member_cur = market()
    sessions = close.index
    fr = RF.fridays(sessions[sessions >= "2017-01-01"])
    d17 = fr[(fr >= "2017-01-01") & (fr <= "2017-12-31")]

    def rate(member: pd.DataFrame) -> dict:
        pf = RF.price_features(close, close * 0 + 1, member, d17)
        beta = pf["beta126"].unstack("symbol").reindex(index=d17, columns=close.columns)
        lab = RF.crash_label(close, member, beta, d17)["label_crash"].dropna()
        return {"rows": int(len(lab)), "positives": int(lab.sum()), "base_rate_pct": round(100 * lab.mean(), 2)}

    out = {"fridays_2017": int(len(d17))}
    out["current_file"] = rate(member_cur)
    # rebuilt member matrix on the same close panel: a ticker maps to whichever of its aliases is a close column
    cols = set(close.columns)
    member = pd.DataFrame(False, index=close.index, columns=close.columns)
    unmapped, member_fridays, covered_fridays = set(), 0, 0
    for row in r.itertuples():
        col = next((a for a in [row.ticker] + row.aliases.split("|") if a in cols), None)
        n_fri = int(((d17 >= row.from_date) & (d17 <= row.to_date)).sum())
        member_fridays += n_fri
        if col is None:
            if n_fri:
                unmapped.add(row.ticker)
            continue
        member.loc[row.from_date:row.to_date, col] = True
        s = close[col].reindex(d17)
        covered_fridays += int((s.notna() & (d17 >= row.from_date) & (d17 <= row.to_date)).sum())
    out["rebuilt_file"] = rate(member)
    out["rebuilt_coverage"] = {
        "member_fridays_2017": member_fridays, "member_fridays_with_close": covered_fridays,
        "coverage_pct": round(100 * covered_fridays / member_fridays, 2) if member_fridays else None,
        "members_2017_without_close_column": sorted(unmapped)}
    cur_mf = int(member_cur.reindex(d17).to_numpy().sum())
    out["current_coverage"] = {"member_fridays_2017_with_close_column": cur_mf}
    out["anchor_reproduced"] = bool(out["current_file"]["base_rate_pct"] == ANCHOR_5_99)
    return out


def main() -> int:
    rn = B.renames()
    r, c = rebuilt(), current(rn)
    m = monthly(r, c)
    m.to_csv(OUT_DIFF, index=False)
    ev = pd.read_csv(EXPLORE / "2026-11-30_membership_rebuild_events_resolved.csv", parse_dates=["effective"])
    man = pd.read_csv(B.MANIFEST)
    plog = json.loads(B.PARSE_LOG.read_text(encoding="utf-8"))
    blog = json.loads((EXPLORE / "2026-11-30_membership_rebuild_build_log.json").read_text(encoding="utf-8"))
    idx, src = price_index()
    lv = leavers(r, idx)
    lv.to_csv(OUT_LEAVERS, index=False)
    sc = symbol_check(idx, rn)
    sc.to_csv(OUT_SYMS, index=False)
    exc = m[(m.n_rebuilt < 490) | (m.n_rebuilt > 510)]
    off500 = m[m.n_rebuilt != 500].groupby("n_rebuilt").month_end.agg(["min", "max", "size"])
    m1718 = m[(pd.to_datetime(m.month_end) <= "2018-12-31")]
    m19 = m[pd.to_datetime(m.month_end) >= "2019-01-01"]
    rep = {
        "releases": {
            "listing_items_selected": int(len(man)),
            "fetched_ok": int((man.fetch_status == "ok").sum()),
            "not_fetched": man.loc[man.fetch_status != "ok", ["file", "title", "fetch_status"]].to_dict("records"),
            "read": int(len(plog)),
            "with_nifty500_change": sorted(f for f, v in plog.items() if v["events"]),
            "n_with_nifty500_change": int(sum(1 for v in plog.values() if v["events"])),
            "ocr": {f: v["text_method"] for f, v in plog.items() if v["text_method"] != "pypdf"},
            "mention_nifty500_but_no_table_event": {f: v["title"] for f, v in plog.items()
                                                    if v["n500_mentioned"] and not v["events"]},
            "unparsed_rows": {f: v["unparsed_rows"] for f, v in plog.items() if v["unparsed_rows"]}},
        "symbols": {"distinct_parsed": int(len(sc)), "unknown_to_any_source": sc.loc[~sc.known, "symbol_raw"].tolist()},
        "events": {"raw": blog["events_raw"], "resolved": blog["events_resolved"],
                   "effective_dates": blog["effective_dates"], "fix_counts": pd.Series(
                       [f["fix"] for f in blog["fixes"]]).value_counts().to_dict(),
                   "roll_issues": len(blog["roll_issues"])},
        "members_per_month_end": {
            "min": int(m.n_rebuilt.min()), "max": int(m.n_rebuilt.max()),
            "exceptions_outside_490_510": exc[["month_end", "n_rebuilt"]].astype(str).to_dict("records"),
            "months_not_exactly_500": {str(k): {"first": str(v["min"]), "last": str(v["max"]), "months": int(v["size"])}
                                       for k, v in off500.iterrows()},
            "current_file_min": int(m.n_current.min()), "current_file_max": int(m.n_current.max())},
        "exits_per_year": ev[ev.action == "drop"].groupby(ev.effective.dt.year).size().astype(int).to_dict(),
        "adds_per_year": ev[ev.action == "add"].groupby(ev.effective.dt.year).size().astype(int).to_dict(),
        "agreement_vs_current_2019_on": {"mean": round(float(m19.agreement_rate.mean()), 4),
                                         "min": round(float(m19.agreement_rate.min()), 4),
                                         "min_month": str(m19.loc[m19.agreement_rate.idxmin(), "month_end"]),
                                         "mean_only_rebuilt": round(float(m19.n_only_rebuilt.mean()), 1),
                                         "mean_only_current": round(float(m19.n_only_current.mean()), 1)},
        "agreement_vs_current_2017_2018": {"mean": round(float(m1718.agreement_rate.mean()), 4),
                                           "min": round(float(m1718.agreement_rate.min()), 4)},
        "member_months_changed_2017_2018": {
            "month_ends": int(len(m1718)), "only_rebuilt": int(m1718.n_only_rebuilt.sum()),
            "only_current": int(m1718.n_only_current.sum()),
            "total_symmetric": int(m1718.n_only_rebuilt.sum() + m1718.n_only_current.sum()),
            "rebuilt_member_months": int(m1718.n_rebuilt.sum()),
            "share_of_rebuilt_pct": round(100 * m1718.n_only_rebuilt.sum() / m1718.n_rebuilt.sum(), 2)},
        "leavers_without_price": {"source": src, "n": int(len(lv)), "tickers": lv.ticker.tolist(),
                                  "n_leavers": int(r.ticker[r.to_date < MONTH_ENDS[-1]].nunique())},
        "crash_label_2017": crash(r, rn),
    }
    OUT_JSON.write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k not in ("releases",)}, indent=1, default=str)[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
