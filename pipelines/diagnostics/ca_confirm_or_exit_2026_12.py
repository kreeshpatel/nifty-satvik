"""MEASUREMENT (owner item A, 2026-12-04): the confirm-or-exit corporate-action rule (nq/data/ca_confirm.py) on the
5,544 historical holds of #274, side by side with the live www rule (#227) and the two #274 rules.

Method, committed before this script was run: diagnostics/research/2026-12_ca_confirm_or_exit/METHOD.md.

    CAR_BHAV=.../bhavcopy.parquet python pipelines/diagnostics/ca_confirm_or_exit_2026_12.py \
        BC_ALL.csv AN_CA.csv VENDOR_SPLITS.json ANCHOR274_DIR OUT_DIR

  BC_ALL.csv       pipelines/diagnostics/bc_file_cache_2026_12.py output (every Bc*.csv row, with file_date)
  AN_CA.csv        CA-type lines of every An*.txt (file_date, symbol, text; ca_confirm.parse_an on each zip)
  VENDOR_SPLITS    {symbol: {ok, splits: {date: ratio}}} from yfinance Ticker.splits
  ANCHOR274_DIR    a fresh run of ca_release_two_source_2026_12.py (its decisions files): the anchor and the three
                   comparison rules
Raw exchange files are never written here; outputs are derived rows only.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nq.data import bhavcopy as BC  # noqa: E402
from nq.data import ca_confirm as C  # noqa: E402
from nq.data import ca_engine as E  # noqa: E402
from nq.data import ca_release as R  # noqa: E402
from nq.data import genuine_move as GM  # noqa: E402

LO, HI = "2019-01-01", "2026-06-24"
YEARS = (pd.Timestamp(HI) - pd.Timestamp(LO)).days / 365.25
ANCHOR = {"www": 3410, "original": 1837, "revised": 4573}          # #274 summary.json, released of 5,544 holds
REG = ROOT / "data"


def sources_by_symbol(bc_path, an_path, vendor_path) -> dict:
    src: dict[str, list] = {}
    add = lambda s, rec: src.setdefault(str(s).strip(), []).append(rec)  # noqa: E731
    bc = R.prepare_bc(pd.read_csv(bc_path, dtype=str))
    share = bc[bc["purpose"].str.contains(R.SHARE)]
    for r in share.itertuples(index=False):
        for d in {r.ex, r.rec}:
            if pd.notna(d):
                add(r.symbol, {"source": "bc", "ca_date": d, "published": r.file_date, "detail": r.purpose})
    an = pd.read_csv(an_path, parse_dates=["file_date"]).dropna(subset=["symbol"])
    for r in an.itertuples(index=False):
        add(r.symbol, {"source": "an", "ca_date": None, "published": r.file_date, "detail": r.text})
    for sym, v in json.loads(Path(vendor_path).read_text()).items():
        for d, x in (v.get("splits") or {}).items():
            add(sym, {"source": "vendor", "ca_date": pd.Timestamp(d), "published": pd.Timestamp(d),
                      "detail": f"split ratio {x}", "factor": (1.0 / x) if x and x > 0 else None})
    dem = pd.read_csv(REG / "corporate_actions_demerger_register.csv", comment="#")
    for r in dem.itertuples(index=False):
        imp = float(r.implied_factor) if pd.notna(r.implied_factor) else None
        add(r.ticker, {"source": "register", "ca_date": pd.Timestamp(r.ex_date), "published": pd.Timestamp(r.ex_date),
                       "detail": f"demerger register: {r.subject}",
                       "factor": (1.0 / imp) if imp and imp > 0 and abs(imp - 1) > 1e-9 else None})
    ph = pd.read_csv(REG / "corporate_actions_post_harvest.csv", comment="#")
    for r in ph.itertuples(index=False):
        add(r.symbol, {"source": "register", "ca_date": pd.Timestamp(r.ex_date), "published": pd.Timestamp(r.ex_date),
                       "detail": f"post-harvest: {r.subject}",
                       "factor": float(r.implied_factor) if pd.notna(r.implied_factor) else None})
    fc = pd.read_csv(REG / "corporate_actions_factor_corrections.csv", comment="#")
    for r in fc[fc["true_kind"].astype(str).str.upper() != "NONE"].itertuples(index=False):
        add(r.symbol, {"source": "register", "ca_date": pd.Timestamp(r.ex_date), "published": pd.Timestamp(r.ex_date),
                       "detail": f"factor correction: {r.true_kind}",
                       "factor": float(r.factor) if pd.notna(r.factor) and float(r.factor) != 1.0 else None})
    return src, bc


def own_book_names() -> set:
    """Symbols the live book or the call record actually held or called (METHOD_v2.md): the tickers in
    results/issued_calls.json plus those in results/paper_trades_10l.jsonl."""
    out = set()
    ic = ROOT / "results" / "issued_calls.json"
    if ic.exists():
        out |= {r.get("ticker") for r in json.loads(ic.read_text(encoding="utf-8")).get("rows", [])}
    pt = ROOT / "results" / "paper_trades_10l.jsonl"
    if pt.exists():
        for ln in pt.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                x = json.loads(ln)
                out.add(x.get("ticker") or x.get("symbol"))
    return {t for t in out if t}


def main(bc_path, an_path, vendor_path, anchor_dir, out_dir) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    anchor_dir = Path(anchor_dir)
    pick = lambda n: next(q for q in (anchor_dir / f"{n}.csv.gz", anchor_dir / f"{n}.csv") if q.exists())  # noqa: E731
    dorig = pd.read_csv(pick("decisions_original"))
    drev = pd.read_csv(pick("decisions_revised"))
    holds = dorig[dorig["set"].str.startswith("hold")].copy()
    hrev = drev[drev["set"].str.startswith("hold")].set_index(["symbol", "date"])
    got = {"www": int(holds["www_227_released"].sum()), "original": int(holds["released"].sum()),
           "revised": int(hrev["released"].sum())}
    print("anchor (#274 released of", len(holds), "holds):", got, "expected", ANCHOR, flush=True)
    if len(holds) != 5544 or got != ANCHOR:
        raise SystemExit("ANCHOR MISMATCH: stop")

    b = BC.load(Path(os.environ["CAR_BHAV"]) if os.environ.get("CAR_BHAV") else BC.STORE)
    b = b[b["series"].isin(["EQ", "BE", "BZ"]) & (b["date"] <= pd.Timestamp(HI) + pd.Timedelta(days=30))]
    b = b.sort_values(["symbol", "date"]).drop_duplicates(["symbol", "date"])
    cal = pd.DatetimeIndex(sorted(b["date"].unique()))
    # previous close = the symbol's previous SESSION close in this file, as GM.hold_candidates uses; the bhavcopy
    # prev_close column is exchange-ADJUSTED on ex-dates, so a real split would show no gap (found before reporting)
    b["prev_session_close"] = b.groupby("symbol")["close"].shift(1)
    px = b.set_index(["symbol", "date"])[["open", "close", "prev_session_close"]]
    qty = {s: g.set_index("date")["volume"] for s, g in b.groupby("symbol")}
    hlc = {s: g.set_index("date")[["high", "low", "close"]] for s, g in b.groupby("symbol")}
    own = own_book_names()

    src, bc = sources_by_symbol(bc_path, an_path, vendor_path)
    ch = E.load_symbol_changes()
    changes = pd.DataFrame({"old": ch["old"], "new": ch["new"], "effective": ch["effective"].dt.strftime("%d-%b-%Y")})
    bc_div = bc[~bc["purpose"].str.contains(R.SHARE)]
    div_by = {s: g for s, g in bc_div.groupby("symbol")}

    rows = []
    for h in holds.itertuples(index=False):
        sym, day = h.symbol, pd.Timestamp(h.date)
        p = px.loc[(sym, day)] if (sym, day) in px.index else None
        prev = None
        if p is not None and pd.notna(p["prev_session_close"]):
            prev = float(p["prev_session_close"])
        names = GM.aliases(sym, changes)
        ss = [s for n in names for s in src.get(n, [])]
        vol = C.volume_ratio(qty[sym], day) if sym in qty else None
        r = C.evaluate(sym, day, prev, None if p is None else float(p["close"]),
                       None if p is None else float(p["open"]), cal, ss, vol)
        # truth (METHOD.md): bc/vendor/register share-count events within +-5 sessions at ANY publication date;
        # every ratio-shaped gap whose volume is ratio-consistent; An only together with a physical check
        i = cal.searchsorted(day)
        lo, hi = cal[max(0, i - C.WINDOW)], cal[min(len(cal) - 1, i + C.WINDOW)]
        d = pd.Timestamp(r["decision_session"]) if r["decision_session"] else hi
        tsrc = sorted({s["source"] for s in ss if s["ca_date"] is not None and lo <= s["ca_date"] <= hi})
        phys = r["ratio_shape"] is not None or r["volume_consistent"]
        if r["ratio_shape"] is not None and r["volume_consistent"]:
            tsrc.append("ratio+volume")
        if phys and any(s["source"] == "an" and cal[max(0, i - C.AN_REACH)] <= s["published"] <= d for s in ss):
            tsrc.append("an+physical")
        div_only = False
        if not tsrc:
            dv = pd.concat([div_by[n] for n in names if n in div_by]) if any(n in div_by for n in names) else None
            div_only = dv is not None and bool((dv["ex"].between(lo, hi) | dv["rec"].between(lo, hi)).any())
        atr = C.atr_pct(hlc[sym], day) if sym in hlc else None
        r2 = C.evaluate_v2(sym, day, prev, None if p is None else float(p["close"]),
                           None if p is None else float(p["open"]), cal, ss, vol, atr)
        rf = C.evaluate_v2_final(sym, day, prev, None if p is None else float(p["close"]),
                                 None if p is None else float(p["open"]), cal, ss, vol)
        r.update(vf_action=rf["action"], vf_confirmed_by="|".join(rf["confirmed_by"]),
                 vf_later_confirmed_by="|".join(rf["later_confirmed_by"]), vf_dated_no_match="|".join(rf["dated_no_match"]),
                 vf_dated_mismatch_exit=bool(rf["dated_mismatch_exit"]))
        r.update(v2_action=r2["action"], v2_confirmed_by="|".join(r2["confirmed_by"]),
                 v2_later_confirmed_by="|".join(r2["later_confirmed_by"]), v2_amber_ca_expected=r2["amber_ca_expected"],
                 v2_dated_no_match="|".join(r2["dated_no_match"]), atr_pct=r2["atr_pct"], own_book=sym in own or bool(names & own))
        r.update(truth=bool(tsrc), truth_sources="|".join(tsrc), truth_plus=bool(tsrc) or pd.notna(h.real_ca),
                 dividend_only_bc=div_only, in_nifty500=bool(h.in_nifty500), set=h.set,
                 www_released=bool(h.www_227_released), original_released=bool(h.released),
                 revised_released=bool(hrev.loc[(sym, h.date), "released"]))
        r["confirmed_by"] = "|".join(r["confirmed_by"])
        r["later_confirmed_by"] = "|".join(r["later_confirmed_by"])
        rows.append(r)
    D = pd.DataFrame(rows)

    def table(D, tcol):
        T = D[tcol]
        res = {}
        own = D["own_book"]
        for name, col, later in (("confirm_or_exit_v2", "v2_action", "v2_later_confirmed_by"),
                                 ("confirm_or_exit_v2_final", "vf_action", "vf_later_confirmed_by")):
            keep, ex = D[col] == "restate", D[col] == "exit_pending_ca"
            res[name] = {"restated_correctly": int((keep & T).sum()), "unnecessary_exits": int((ex & T).sum()),
                         "unnecessary_exits_per_year": round(float((ex & T).sum()) / YEARS, 1),
                         "unnecessary_exits_own_book": int((ex & T & own).sum()),
                         "unnecessary_exits_own_book_per_year": round(float((ex & T & own).sum()) / YEARS, 2),
                         "real_CA_to_normal_stops": int(((D[col] == "normal") & T).sum()),
                         "crashes_correctly_exited": int((~keep & ~T).sum()),
                         "crashes_held_past_weekly_close": int((keep & ~T).sum()),
                         "crashes_held_nifty500": int((keep & ~T & D["in_nifty500"]).sum()),
                         "crashes_held_own_book": int((keep & ~T & own).sum()),
                         "restatements_needed": int((keep & T).sum() + (ex & T & (D[later] != "")).sum()),
                         "action_counts": D[col].value_counts().to_dict()}
        coe_keep = D["action"] == "restate"
        coe_exit = D["action"] == "exit_pending_ca"
        res["confirm_or_exit"] = {
            "unnecessary_exits_own_book_per_year": round(float((coe_exit & T & own).sum()) / YEARS, 2),
            "crashes_held_own_book": int((coe_keep & ~T & own).sum()),
            "restated_correctly": int((coe_keep & T).sum()),
            "unnecessary_exits": int((coe_exit & T).sum()),
            "unnecessary_exits_per_year": round(float((coe_exit & T).sum()) / YEARS, 1),
            "real_CA_to_normal_stops": int(((D["action"] == "normal") & T).sum()),
            "crashes_correctly_exited": int((~coe_keep & ~T).sum()),
            "crashes_held_past_weekly_close": int((coe_keep & ~T).sum()),
            "crashes_held_nifty500": int((coe_keep & ~T & D["in_nifty500"]).sum()),
            "restatements_needed": int((coe_keep & T).sum() + (coe_exit & T & (D["later_confirmed_by"] != "")).sum()),
            "action_counts": D["action"].value_counts().to_dict(),
        }
        for rule, col in (("www_227", "www_released"), ("f274_original", "original_released"),
                          ("f274_revised", "revised_released")):
            rel = D[col]
            res[rule] = {
                "restated_correctly": int((~rel & T).sum()),
                "unnecessary_exits": int((rel & T).sum()),
                "unnecessary_exits_per_year": round(float((rel & T).sum()) / YEARS, 1),
                "unnecessary_exits_own_book_per_year": round(float((rel & T & own).sum()) / YEARS, 2),
                "crashes_held_own_book": int((~rel & ~T & own).sum()),
                "crashes_correctly_exited": int((rel & ~T).sum()),
                "crashes_held_past_weekly_close": int((~rel & ~T).sum()),
                "crashes_held_nifty500": int((~rel & ~T & D["in_nifty500"]).sum()),
                "restatements_needed": int((~rel & T).sum()),
            }
        return res

    summ = {"n_holds": int(len(D)), "years": round(YEARS, 2), "anchor_274_released": got,
            "truth_events": int(D["truth"].sum()), "truth_plus_events": int(D["truth_plus"].sum()),
            "truth_by_source": D.loc[D["truth"], "truth_sources"].str.split("|").explode().value_counts().to_dict(),
            "truth_from_ratio_volume_only": int((D["truth_sources"] == "ratio+volume").sum()),
            "dividend_only_bc_gaps": int(D["dividend_only_bc"].sum()),
            "volume_known": int(D["vol_ratio"].notna().sum()),
            "confirmations_by_source": D.loc[D["action"] == "restate", "confirmed_by"].str.split("|").explode()
                                        .str.split(":").str[0].value_counts().to_dict(),
            "truth": table(D, "truth"), "truth_plus": table(D, "truth_plus")}
    if summ["truth"]["confirm_or_exit"]["crashes_held_past_weekly_close"] != 39:
        raise SystemExit("ANCHOR MISMATCH: v1 no longer reproduces 39 crashes held")
    held = D[(D["action"] == "restate") & ~D["truth"]]
    held2 = D[(D["v2_action"] == "restate") & ~D["truth"]]
    heldf = D[(D["vf_action"] == "restate") & ~D["truth"]]
    summ["vf_confirmations_by_source"] = D.loc[D["vf_action"] == "restate", "vf_confirmed_by"].str.split("|")         .explode().str.split(":").str[0].value_counts().to_dict()
    summ["vf_dated_mismatch_exits"] = int(D["vf_dated_mismatch_exit"].sum())
    summ["vf_dated_mismatch_exits_on_truth"] = int((D["vf_dated_mismatch_exit"] & D["truth"]).sum())
    summ["own_book_names"] = len(own)
    summ["own_book_holds"] = int(D["own_book"].sum())
    summ["v2_amber_ca_expected"] = int(D["v2_amber_ca_expected"].sum())
    summ["v2_confirmations_by_source"] = D.loc[D["v2_action"] == "restate", "v2_confirmed_by"].str.split("|") \
        .explode().str.split(":").str[0].value_counts().to_dict()
    summ["crashes_held_by_confirming_source"] = held["confirmed_by"].str.split("|").explode() \
        .str.split(":").str[0].value_counts().to_dict()
    keep = ["symbol", "date", "set", "close_ratio", "open_ratio", "ratio_shape", "k", "vol_ratio", "volume_consistent",
            "decision_session", "action", "red", "exit_session", "confirmed_by", "later_confirmed_by", "truth",
            "truth_sources", "truth_plus", "in_nifty500", "www_released", "original_released", "revised_released",
            "v2_action", "v2_confirmed_by", "v2_later_confirmed_by", "v2_amber_ca_expected", "v2_dated_no_match",
            "atr_pct", "own_book", "vf_action", "vf_confirmed_by", "vf_later_confirmed_by", "vf_dated_no_match",
            "vf_dated_mismatch_exit"]
    D[keep].to_csv(out / "decisions_confirm_or_exit.csv.gz", index=False)
    held[keep].to_csv(out / "crashes_held.csv", index=False)
    held2[keep].to_csv(out / "crashes_held_v2.csv", index=False)
    heldf[keep].to_csv(out / "crashes_held_v2final.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summ, indent=1, default=str), encoding="utf-8")
    print(json.dumps(summ, indent=1, default=str))
    return summ


if __name__ == "__main__":
    main(*sys.argv[1:6])
