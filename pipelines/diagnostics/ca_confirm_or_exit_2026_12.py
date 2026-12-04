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
                      "detail": f"split ratio {x}"})
    dem = pd.read_csv(REG / "corporate_actions_demerger_register.csv", comment="#")
    for r in dem.itertuples(index=False):
        add(r.ticker, {"source": "register", "ca_date": pd.Timestamp(r.ex_date), "published": pd.Timestamp(r.ex_date),
                       "detail": f"demerger register: {r.subject}"})
    ph = pd.read_csv(REG / "corporate_actions_post_harvest.csv", comment="#")
    for r in ph.itertuples(index=False):
        add(r.symbol, {"source": "register", "ca_date": pd.Timestamp(r.ex_date), "published": pd.Timestamp(r.ex_date),
                       "detail": f"post-harvest: {r.subject}"})
    fc = pd.read_csv(REG / "corporate_actions_factor_corrections.csv", comment="#")
    for r in fc[fc["true_kind"].astype(str).str.upper() != "NONE"].itertuples(index=False):
        add(r.symbol, {"source": "register", "ca_date": pd.Timestamp(r.ex_date), "published": pd.Timestamp(r.ex_date),
                       "detail": f"factor correction: {r.true_kind}"})
    return src, bc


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
        coe_keep = D["action"] == "restate"
        coe_exit = D["action"] == "exit_pending_ca"
        res["confirm_or_exit"] = {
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
    held = D[(D["action"] == "restate") & ~D["truth"]]
    summ["crashes_held_by_confirming_source"] = held["confirmed_by"].str.split("|").explode() \
        .str.split(":").str[0].value_counts().to_dict()
    keep = ["symbol", "date", "set", "close_ratio", "open_ratio", "ratio_shape", "k", "vol_ratio", "volume_consistent",
            "decision_session", "action", "red", "exit_session", "confirmed_by", "later_confirmed_by", "truth",
            "truth_sources", "truth_plus", "in_nifty500", "www_released", "original_released", "revised_released"]
    D[keep].to_csv(out / "decisions_confirm_or_exit.csv.gz", index=False)
    held[keep].to_csv(out / "crashes_held.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summ, indent=1, default=str), encoding="utf-8")
    print(json.dumps(summ, indent=1, default=str))
    return summ


if __name__ == "__main__":
    main(*sys.argv[1:6])
