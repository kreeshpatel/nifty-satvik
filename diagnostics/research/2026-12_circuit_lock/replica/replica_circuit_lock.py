"""Blind replica of METHOD.md s1/s2/s4-analytic/s5-counts (circuit-lock, IDEA-33).
Written from METHOD.md only. Does not import nq/ or the study's pipeline scripts.
Uses scripts/run_bhanushali_path1.corrected_universe() for adjusted opens (as spec s4 names)."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

WT = Path(__file__).resolve().parents[4]
DATA = Path("C:/nifty-satvik/data")
OUT = Path(__file__).resolve().parent / "replica_results.json"
BANDS = np.array([0.02, 0.05, 0.10, 0.20])
TICK = 0.005
TOL = 0.001 + 1e-9  # 0.1pp

# ---------- 1. lock flags ----------
b = pd.read_parquet(DATA / "bhavcopy.parquet",
                    columns=["date", "symbol", "series", "prev_close", "open", "high", "low", "close"])
b = b[b.series.isin(["EQ", "BE", "BZ"])]
b = b[(b.date >= "2019-01-01") & (b.date <= "2026-12-03")]
b["prio"] = b.series.map({"EQ": 0, "BE": 1, "BZ": 2})
b = b.sort_values(["date", "symbol", "prio"]).drop_duplicates(["date", "symbol"], keep="first")
pc = b.prev_close.where(b.prev_close > 0)
r = b.close / pc - 1
ro = b.open / pc - 1


def near_band(x, sign):
    d = np.abs(x.values[:, None] - sign * BANDS[None, :])
    return pd.Series((d <= TOL).any(axis=1), index=x.index) & x.notna()


one_px = ((b.high - b.low).abs() < TICK) & ((b.high - b.close).abs() < TICK)
b["L_FULL"] = one_px & near_band(r, -1)
b["U_FULL"] = one_px & near_band(r, +1)
b["L_OPEN"] = ((b.open - b.low).abs() < TICK) & near_band(ro, -1)
b["U_OPEN"] = ((b.open - b.high).abs() < TICK) & near_band(ro, +1)
res = {"q1_flag_counts": {k: int(b[k].sum()) for k in ["L_FULL", "U_FULL", "L_OPEN", "U_OPEN"]},
       "q1_rows": int(len(b))}
res["q1_full_subset_of_open"] = {"L": bool((~b.L_FULL | b.L_OPEN).all()), "U": bool((~b.U_FULL | b.U_OPEN).all())}
res["q1_full_not_open"] = {"L": int((b.L_FULL & ~b.L_OPEN).sum()), "U": int((b.U_FULL & ~b.U_OPEN).sum())}

# ---------- 2. NSE band-hitter validation ----------
h = pd.read_parquet(DATA / "nse_bands" / "band_hitters.parquet")
hs = set(zip(h.date, h.symbol, h.side))
hss = set(zip(h.date, h.symbol, h.series, h.side))
v = b[(b.series == "EQ") & (b.date <= "2026-12-01")]
q2 = {}
for flag, side in [("L_FULL", "L"), ("U_FULL", "H"), ("L_OPEN", "L"), ("U_OPEN", "H")]:
    f = v[v[flag]]
    m_any = [(d, s, side) in hs for d, s in zip(f.date, f.symbol)]
    m_eq = [(d, s, "EQ", side) in hss for d, s in zip(f.date, f.symbol)]
    q2[flag] = {"n": int(len(f)), "share_listed_same_side_any_series": float(np.mean(m_any)) if len(f) else None,
                "share_listed_same_side_EQ": float(np.mean(m_eq)) if len(f) else None}
res["q2_nse_validation"] = q2

# ---------- symbol mapping ----------
amap = json.load(open(DATA / "delisted_alias_map.json"))["aliases"]
flags = b.set_index(["symbol", "date"])[["L_FULL", "U_FULL", "L_OPEN", "U_OPEN"]]
present = set(flags.index)
unmatched = []


def lookup(tkr, date):
    """as-is first; else alias old->new within valid_until. None = unmatched (treated as not locked)."""
    d = pd.Timestamp(date)
    if (tkr, d) in present:
        return flags.loc[(tkr, d)]
    a = amap.get(tkr)
    if a and ("valid_until" not in a or d <= pd.Timestamp(a["valid_until"])):
        if (a["to"], d) in present:
            return flags.loc[(a["to"], d)]
    unmatched.append((tkr, str(d.date())))
    return None


def is_(tkr, date, flag):
    if date is None or pd.isna(date):
        return False
    row = lookup(tkr, date)
    return bool(row[flag]) if row is not None else False


# ---------- 3/4. S-file ----------
s = pd.read_csv(WT / "research/substrate/tv_review/all_trades_uncapped.csv")
s["entry_date"] = pd.to_datetime(s.entry_date)
s = s[s.entry_date <= "2024-06-30"]          # SEALED RULE first
s = s[s.entry_date >= "2019-01-01"].copy()
s["exit_date"] = pd.to_datetime(s.exit_date)
s["tkr"] = s.tv_symbol.str.replace("NSE:", "", regex=False)
unmatched.clear()
s["x_LF"] = [is_(t, d, "L_FULL") for t, d in zip(s.tkr, s.exit_date)]
s["x_LO"] = [is_(t, d, "L_OPEN") for t, d in zip(s.tkr, s.exit_date)]
s["e_UF"] = [is_(t, d, "U_FULL") for t, d in zip(s.tkr, s.entry_date)]
s["e_UO"] = [is_(t, d, "U_OPEN") for t, d in zip(s.tkr, s.entry_date)]
s_unmatched = sorted(set(unmatched))
stop = s.reason.str.startswith("stop")
noeos = s.reason != "eos"
q3 = {"rows": int(len(s)), "sum_R": round(float(s.R.sum()), 4),
      "reason_counts": s.reason.value_counts().to_dict(),
      "stop_exits": int(stop.sum()),
      "stop_exits_L_FULL": int((stop & s.x_LF).sum()), "stop_exits_L_OPEN": int((stop & s.x_LO).sum()),
      "all_exits_L_FULL_incl_eos": int(s.x_LF.sum()), "all_exits_L_FULL_excl_eos": int((s.x_LF & noeos).sum()),
      "all_exits_L_OPEN_excl_eos": int((s.x_LO & noeos).sum()),
      "entries_U_FULL": int(s.e_UF.sum()), "entries_U_OPEN": int(s.e_UO.sum()),
      "unmatched_ticker_dates": len(s_unmatched), "unmatched": s_unmatched}
q3["detail_L_FULL_exits"] = s[s.x_LF][["tkr", "entry_date", "exit_date", "reason", "R"]].astype(str).to_dict("records")
q3["detail_U_FULL_entries"] = s[s.e_UF][["tkr", "entry_date", "reason", "R"]].astype(str).to_dict("records")
res["q3_sfile"] = q3

sys.path.insert(0, str(WT))
try:
    from scripts.run_bhanushali_path1 import corrected_universe
    ohlcv = corrected_universe()
    price_src = "scripts.run_bhanushali_path1.corrected_universe()"
except Exception as e:  # fallback
    import pickle
    ohlcv = pickle.load(open(DATA / "ohlcv.pkl", "rb"))
    price_src = f"data/ohlcv.pkl (import failed: {e!r})"


def delta_r(flag):
    out, tot = [], 0.0
    col = "x_LF" if flag == "L_FULL" else "x_LO"
    for _, t in s[s[col] & noeos].iterrows():
        df = ohlcv.get(t.tkr)
        rec = {"tkr": t.tkr, "exit_date": str(t.exit_date.date()), "reason": t.reason, "exit_px": t.exit_px,
               "entry": t.entry, "stop": t.stop}
        if df is None:
            rec["status"] = "no adjusted series"; out.append(rec); continue
        later = df[df.index > t.exit_date]
        new = None
        for d, row in later.iterrows():
            if not is_(t.tkr, d, flag):  # first later session not locked under the same definition
                new = (d, float(row["Open"])); break
        if new is None:
            rec["status"] = "no later unlocked session"; out.append(rec); continue
        w = 0.5 if t.reason.endswith("_half") else 1.0
        dr = w * (new[1] - t.exit_px) / (t.entry - t.stop)
        rec.update(new_date=str(new[0].date()), open_new=new[1], w=w, dR=round(dr, 4))
        out.append(rec); tot += dr
    return {"sum_dR": round(tot, 4), "n": len(out), "trades": out}


res["q4_price_source"] = price_src
res["q4_dR_L_FULL"] = delta_r("L_FULL")
res["q4_dR_L_OPEN"] = delta_r("L_OPEN")

# ---------- 5. live record ----------
ic = json.load(open(WT / "results/issued_calls.json"))["rows"]
pt = [json.loads(l) for l in open(WT / "results/paper_trades_10l.jsonl") if l.strip()]


def live(rows):
    rows = [x for x in rows if x.get("entry_date")]
    unmatched.clear()
    o = {"rows_with_entry": len(rows),
         "rows_with_exit": sum(1 for x in rows if x.get("exit_date")),
         "entries_U_FULL": [x["ticker"] + ":" + x["entry_date"] for x in rows if is_(x["ticker"], x["entry_date"], "U_FULL")],
         "entries_U_OPEN": [x["ticker"] + ":" + x["entry_date"] for x in rows if is_(x["ticker"], x["entry_date"], "U_OPEN")],
         "exits_L_FULL": [f'{x["ticker"]}:{x.get("exit_date")}:{x.get("exit_reason")}' for x in rows if is_(x["ticker"], x.get("exit_date"), "L_FULL")],
         "exits_L_OPEN": [f'{x["ticker"]}:{x.get("exit_date")}:{x.get("exit_reason")}' for x in rows if is_(x["ticker"], x.get("exit_date"), "L_OPEN")]}
    o["unmatched"] = sorted(set(unmatched))
    return o


res["q5_issued_calls"] = live(ic)
res["q5_paper_trades_10l"] = live(pt)

OUT.write_text(json.dumps(res, indent=1, default=str))
for k in ["q1_rows", "q1_flag_counts", "q1_full_subset_of_open", "q1_full_not_open", "q2_nse_validation"]:
    print(k, res[k])
print({k: v for k, v in q3.items() if not k.startswith("detail")})
print("dR L_FULL", res["q4_dR_L_FULL"]["sum_dR"], res["q4_dR_L_FULL"]["n"],
      "| dR L_OPEN", res["q4_dR_L_OPEN"]["sum_dR"], res["q4_dR_L_OPEN"]["n"], price_src)
for k in ["q5_issued_calls", "q5_paper_trades_10l"]:
    print(k, res[k])
