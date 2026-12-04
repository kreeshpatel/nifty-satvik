"""Clean-room re-implementation of the NSE weekly-swing (Bhanushali / 0094-family) book.

Written ONLY from the written specs (docs/WEEKLY_SWING_STRATEGY.md, docs/BHANUSHALI_REPRODUCE.md,
docs/BHANUSHALI_STRATEGY.md, ADR 0008/0009/0010/0017, skills/repo-map prose, and the tv_review
RULES_SPEC PDFs). No repo code was read or imported. pandas + numpy only.

Inputs (read directly):
  data/bhavcopy.parquet                       raw NSE bhavcopy (unadjusted)
  data/nifty500_membership_v2.csv             PIT membership (primary)
  data/nifty500_membership_rebuilt.parquet    alias groups (symbol stitching) + sensitivity membership
  research/exports/benchmark_nifty50.csv      Nifty-50 daily close (CRS denominator)
  data/corporate_actions_*.csv                demerger register, used only as a cross-check

Every place the spec is silent is marked  # AMBIGUITY Axx  and listed in README.md.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path("C:/nifty-satvik")
OUT = Path(__file__).resolve().parent

import os
BHAV = Path(os.environ.get("CLEANROOM_BHAV", str(REPO / "data/bhavcopy.parquet")))
MEM_V2 = REPO / "data/nifty500_membership_v2.csv"
MEM_RB = REPO / "data/nifty500_membership_rebuilt.parquet"
N50 = REPO / "research/exports/benchmark_nifty50.csv"
DEMERGER_REG = REPO / "data/corporate_actions_demerger_register.csv"

# ---- frozen constants (BHANUSHALI_REPRODUCE.md §3.7) -----------------------------------------
WSMA_LEN = 44          # weekly SMA length (owner-mandated SMA, never EMA)
SLOPE_LB = 13          # weeks
SLOPE_MIN = 0.03
TOUCH_BAND = 0.07
CRS_LEN = 40
TRAIL_SMA_DAYS = 20
TRAIL_PCT = 0.04
TARGET_R = 2.0
CAP_WEEKS = 13
RISK_PCT = 0.02
EQ0 = 1_000_000.0
MIN_BARS = 300         # REPRODUCE §3.1 "A name needs >= 300 daily bars to be eligible"

ENTRY_START = pd.Timestamp("2019-01-01")
ENTRY_END = pd.Timestamp("2024-06-30")   # sealed slice begins 2024-07-01: no entries after this

# ---- costs (REPRODUCE §4) --------------------------------------------------------------------
BROKERAGE = 0.0003
STT = 0.001
SLIP_LARGE, SLIP_MID, SLIP_SMALL = 0.0005, 0.0022, 0.0040
ADV_LARGE, ADV_MID = 50e7, 5e7          # Rs 50 cr, Rs 5 cr
IMPACT_ADD = 0.0010                     # +0.10% when order > 0.5% of daily traded value
IMPACT_THRESH = 0.005
MAX_ADV_PART = 0.05


# ================================================================================================
# 1. DATA
# ================================================================================================
def load_alias_groups():
    """symbol -> canonical id, from the rebuilt membership's alias groups.
    A symbol claimed by two different canonical groups is left unmapped (maps to itself)."""
    rb = pd.read_parquet(MEM_RB)
    claims: dict[str, set] = {}
    for _, r in rb.iterrows():
        syms = set(str(r["aliases"]).split("|")) | {r["ticker"]}
        for s in syms:
            claims.setdefault(s, set()).add(r["ticker"])
    amap, conflicts = {}, []
    for s, cs in claims.items():
        if len(cs) == 1:
            amap[s] = next(iter(cs))
        else:
            conflicts.append((s, sorted(cs)))
    return amap, conflicts


def canon(sym, amap):
    return amap.get(sym, sym)


def load_membership(which, amap):
    """Return dict canonical -> list of (from, to) inclusive intervals.  # AMBIGUITY A11 inclusive"""
    if which == "v2":
        m = pd.read_csv(MEM_V2)
    else:
        m = pd.read_parquet(MEM_RB)[["ticker", "from_date", "to_date"]]
    out: dict[str, list] = {}
    for _, r in m.iterrows():
        c = canon(r["ticker"], amap)
        out.setdefault(c, []).append((pd.Timestamp(r["from_date"]), pd.Timestamp(r["to_date"])))
    return out


def is_member(mem, c, d):
    for a, b in mem.get(c, ()):
        if a <= d <= b:
            return True
    return False


def load_daily(universe_canon: set, amap, log):
    """Stitched, split/bonus/demerger back-adjusted daily OHLCV per canonical name.

    Series choice  # AMBIGUITY A1: EQ preferred; BE then BZ used only on dates with no EQ row.
    Adjustment     # AMBIGUITY A2: factor on day t = prev_close_t / close_{t-1} (NSE's own adjusted
                   previous close). No dividend adjustment.
    """
    b = pd.read_parquet(BHAV, columns=["date", "symbol", "series", "prev_close", "open", "high",
                                        "low", "close", "volume"])
    b = b[b["series"].isin(["EQ", "BE", "BZ"])].copy()
    b["date"] = pd.to_datetime(b["date"])
    b["canon"] = b["symbol"].map(lambda s: canon(s, amap))
    b = b[b["canon"].isin(universe_canon)]
    b["pr"] = b["series"].map({"EQ": 0, "BE": 1, "BZ": 2})
    cal = sorted(pd.to_datetime(pd.read_parquet(BHAV, columns=["date"])["date"].unique()))
    prev_cal = {cal[i]: cal[i - 1] for i in range(1, len(cal))}
    # Gap dates: a session missing from the file (e.g. Diwali muhurat, stale-copy days) makes the
    # next day's prev_close differ from our last close for MOST names. Any date on which > 5% of
    # EQ names show prev_close != last close is treated as following a gap (AMBIGUITY A2c).
    e = b[b["series"] == "EQ"].sort_values(["symbol", "date"])
    e_pc = e.groupby("symbol")["close"].shift(1)
    frac = ((e["prev_close"] / e_pc - 1).abs() > 1e-3).groupby(e["date"]).mean()
    gap_dates = set(frac[frac > 0.05].index)
    log["gap_dates"] = sorted(str(x.date()) for x in gap_dates)
    for gd in gap_dates:
        prev_cal.pop(gd, None)

    daily, ca_log, stitch_log = {}, [], []
    demergers = load_demergers(amap)
    for c, g in b.groupby("canon"):
        g = g.sort_values(["date", "pr"])
        syms = g["symbol"].unique()
        if len(syms) > 1:
            # rename stitching: refuse if two symbols trade concurrently for > 5 sessions
            per = {s: set(g.loc[g.symbol == s, "date"]) for s in syms}
            overlap = max(len(per[x] & per[y]) for i, x in enumerate(syms) for y in syms[i + 1:])
            if overlap > 5:
                keep = c if c in per else max(per, key=lambda s: len(per[s]))
                stitch_log.append((c, list(syms), "concurrent->kept " + keep))
                g = g[g.symbol == keep]
            else:
                stitch_log.append((c, list(syms), "stitched"))
            # on an overlap date prefer the symbol whose rows are later (the successor)
            last = g.groupby("symbol")["date"].max().sort_values()
            rank = {s: i for i, s in enumerate(last.index[::-1])}
            g = g.assign(sr=g.symbol.map(rank)).sort_values(["date", "pr", "sr"])
        g = g.drop_duplicates("date", keep="first").set_index("date")
        # --- CA factors (AMBIGUITY A2) ---
        # bhavcopy prev_close is NOT adjusted on ex-dates (verified: HDFCBANK 2019-09-19 1:2 split
        # shows prev_close 2187.75 unadjusted) and the supplied CA files carry no split/bonus
        # register. So: (a) demergers from the register, factor = ex-date open / prior close
        # (NSE's special pre-open discovers the ex price); (b) splits/bonuses DETECTED from prices.
        fac = pd.Series(1.0, index=g.index)
        cl, op, vol = g["close"].values, g["open"].values, g["volume"].values
        dem_dates = demergers.get(c, [])
        for dd in dem_dates:
            idx = g.index.searchsorted(dd)
            if 0 < idx < len(g) and abs((g.index[idx] - dd).days) <= 3:
                f = op[idx] / cl[idx - 1]
                fac.iloc[idx] = f
                ca_log.append((c, g.index[idx], float(f), "demerger_register"))
        for i in range(1, len(g)):
            if fac.iloc[i] != 1.0:
                continue
            rc, ro = cl[i] / cl[i - 1], op[i] / cl[i - 1]
            if not (rc < 0.72 and ro < 0.75):
                continue
            # snap on the OPEN ratio (less intraday drift than the close ratio)
            q = min(CLEAN_RATIOS, key=lambda x: abs(np.log(ro / x)))
            dist = min(abs(ro / q - 1), abs(rc / q - 1))
            fwd = cl[i:i + 10].max() / cl[i - 1]
            vb = np.median(vol[max(0, i - 20):i]) if i > 0 else np.nan
            va = np.median(vol[i:i + 20])
            vr = va / vb if vb > 0 else np.nan
            ok = dist <= 0.12 and fwd < 0.85 and ((np.isfinite(vr) and vr >= 1.1) or dist <= 0.04)
            ca_log.append((c, g.index[i], float(q if ok else rc),
                           f"split_bonus_{'ACCEPT' if ok else 'reject'} ro={ro:.4f} rc={rc:.4f} dist={dist:.3f} vr={vr:.2f}"))
            if ok:
                fac.iloc[i] = q
        # back-adjustment multiplier for date d = product of factors of events strictly after d
        mult = fac[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
        a = pd.DataFrame({
            "open": g["open"] * mult, "high": g["high"] * mult, "low": g["low"] * mult,
            "close": g["close"] * mult, "raw_close": g["close"], "mult": mult,
            "turnover": g["close"] * g["volume"],  # rupee traded value, unaffected by CA
            "symbol": g["symbol"],
        })
        daily[c] = a
    log["stitch"] = stitch_log
    log["ca_events"] = ca_log
    return daily, cal


CLEAN_RATIOS = [1/2, 2/3, 1/3, 1/4, 1/5, 2/5, 3/5, 1/6, 1/8, 1/10, 1/20]


def load_demergers(amap):
    out = {}
    for f in [DEMERGER_REG, REPO / "data/corporate_actions_demergers.csv"]:
        df = pd.read_csv(f, comment="#", header=None, skip_blank_lines=True)
        for _, r in df.iterrows():
            t, dt = str(r[0]).strip(), str(r[1]).strip()
            if t in ("ticker",) or not dt[:4].isdigit():
                continue
            out.setdefault(canon(t, amap), set()).add(pd.Timestamp(dt))
    return {k: sorted(v) for k, v in out.items()}


VENDOR_PKL = REPO / "data/ohlcv.pkl"


def load_daily_vendor(universe_canon: set, amap, log):
    """E1 isolation: the main engine's pinned vendor prices (yfinance, back-adjusted for dividends,
    splits, bonuses), read as data only -- plain pickle, no repo import. No CA processing (already
    adjusted). Tickers are mapped to canonical ids with the same alias map; if two vendor tickers map to
    one canonical name the one with more rows wins (logged)."""
    import pickle
    with open(VENDOR_PKL, "rb") as fh:
        raw = pickle.load(fh)
    by_canon: dict = {}
    for t, df in raw.items():
        c = canon(t, amap)
        if c not in universe_canon or df is None or len(df) == 0:
            continue
        by_canon.setdefault(c, []).append((t, df))
    daily, stitch_log = {}, []
    for c, lst in by_canon.items():
        if len(lst) > 1:
            lst = sorted(lst, key=lambda x: -len(x[1]))
            stitch_log.append((c, [x[0] for x in lst], "vendor_multi->kept " + lst[0][0]))
        t, g = lst[0]
        g = g.dropna(subset=["Open", "High", "Low", "Close"]).sort_index()
        g.index = pd.to_datetime(g.index).tz_localize(None) if getattr(g.index, "tz", None) else pd.to_datetime(g.index)
        g = g[~g.index.duplicated(keep="last")]
        daily[c] = pd.DataFrame({
            "open": g["Open"], "high": g["High"], "low": g["Low"], "close": g["Close"],
            "raw_close": g["Close"], "mult": 1.0, "turnover": g["Close"] * g["Volume"].fillna(0),
            "symbol": t,
        })
    cal = sorted(set().union(*[set(v.index) for v in daily.values()]))
    log["stitch"] = stitch_log
    log["ca_events"] = []
    log["gap_dates"] = []
    return daily, cal


def load_n50():
    n = pd.read_csv(N50, parse_dates=["date"]).dropna()
    iso = n["date"].dt.isocalendar()
    n["wk"] = iso.year.astype(int) * 100 + iso.week.astype(int)
    return n.groupby("wk")["nifty50_close"].last()   # weekly close = last close of ISO week


# ================================================================================================
# 2. WEEKLY FEATURES (REPRODUCE §3.2-3.3)
# ================================================================================================
def weekly_features(d: pd.DataFrame, n50w: pd.Series) -> pd.DataFrame:
    iso = d.index.isocalendar()
    key = iso.year.values.astype(int) * 100 + iso.week.values.astype(int)
    d = d.assign(wk=key, dt=d.index)
    w = d.groupby("wk", sort=True).agg(open=("open", "first"), high=("high", "max"),
                                       low=("low", "min"), close=("close", "last"),
                                       wend=("dt", "last"), wstart=("dt", "first"))
    w = w.sort_values("wend")
    # AMBIGUITY A5: rolling windows run over the stock's own traded weeks (a suspended week is skipped)
    w["wsma"] = w["close"].rolling(WSMA_LEN, min_periods=WSMA_LEN).mean()
    w["slope"] = w["wsma"] / w["wsma"].shift(SLOPE_LB) - 1
    w["n50"] = [n50w.get(k, np.nan) for k in w.index]
    w["rs"] = w["close"] / w["n50"]
    w["rs_sma"] = w["rs"].rolling(CRS_LEN, min_periods=CRS_LEN).mean()
    w["crs_dist"] = w["rs"] / w["rs_sma"] - 1
    w["sma20w"] = w["close"].rolling(20, min_periods=20).mean()
    c1 = w["slope"] >= SLOPE_MIN
    c2 = w["close"] > w["wsma"]
    c3 = (w["low"] <= w["wsma"] * (1 + TOUCH_BAND)) & (w["close"] > w["wsma"])
    c4 = (w["close"] > w["open"]) & ((w["close"] - w["low"]) >= 0.5 * (w["high"] - w["low"]))
    c5 = w["rs"] > w["rs_sma"]
    w["signal"] = (c1 & c2 & c3 & c4 & c5).fillna(False)
    return w


# ================================================================================================
# 3. TRADE GENERATION (uncapped: every filled signal is a trade, one position per name)
# ================================================================================================
def next_iso_week(k):
    y, wn = divmod(int(k), 100)
    d = pd.Timestamp.fromisocalendar(y, wn, 1) + pd.Timedelta(days=7)
    i = d.isocalendar()
    return i[0] * 100 + i[1]


def leg_cost(adv20, notional):
    if not np.isfinite(adv20) or adv20 <= 0:
        slip = SLIP_SMALL
    elif adv20 >= ADV_LARGE:
        slip = SLIP_LARGE
    elif adv20 >= ADV_MID:
        slip = SLIP_MID
    else:
        slip = SLIP_SMALL
    if np.isfinite(adv20) and adv20 > 0 and notional > IMPACT_THRESH * adv20:
        slip += IMPACT_ADD
    return BROKERAGE + STT + slip


def find_fill(d, w, k_sig, ext_cap):
    """Entry week = the ISO week after the setup week (AMBIGUITY A6). First day whose open lies in
    [low_s, high_s] inclusive (A7). Returns (fill_date, entry) or (None, reason)."""
    s = w.loc[k_sig]
    k_ent = next_iso_week(k_sig)
    iso = d.index.isocalendar()
    mask = (iso.year.values.astype(int) * 100 + iso.week.values.astype(int)) == k_ent
    days = d[mask]
    if len(days) == 0:
        return None, "no_bars_next_week"
    for dt, r in days.iterrows():
        if s["low"] <= r["open"] <= s["high"]:
            if ext_cap is not None and r["open"] > s["wsma"] * (1 + ext_cap):
                return None, "ext_cap"   # AMBIGUITY A15: first in-range open over the cap kills the trade
            return dt, float(r["open"])
    return None, "no_in_range_open"


def simulate_exit(d, w, k_sig, fill_dt, entry, stop, variant, data_end):
    """Walk weekly closes from the entry week onward. Returns list of legs (date, px, frac, reason)."""
    sma20d = d["close"].rolling(TRAIL_SMA_DAYS, min_periods=TRAIL_SMA_DAYS).mean()
    R = entry - stop
    target = entry + TARGET_R * R
    weeks = w[w["wend"] >= fill_dt]
    legs = []
    remaining = 1.0
    half_done = False
    trail = -np.inf
    tp_done = False
    max_high = entry
    first = True
    for k, wr in weeks.iterrows():
        wend = wr["wend"]
        # intra-week data from the fill date onward (for MFE / resting limit)
        seg = d[(d.index >= max(fill_dt, wr["wstart"])) & (d.index <= wend)]
        prev_max_high = max_high
        # ---- config P: 40% resting limit at +2R, filled intraweek (ADR-0010) ----
        if variant == "P" and not tp_done:
            for dt, r in seg.iterrows():
                if r["high"] >= target:
                    px = max(target, r["open"]) if dt != fill_dt else target
                    legs.append((dt, px, 0.40, "tp_2R_limit"))
                    remaining -= 0.40
                    tp_done = True
                    break
        if len(seg):
            max_high = max(max_high, float(seg["high"].max()))
        mfe_r = (max_high - entry) / R
        c = wr["close"]
        held_days = (wend - fill_dt).days
        nxt = d.index[d.index > wend]
        exit_dt = nxt[0] if len(nxt) else None
        exit_px = float(d.loc[exit_dt, "open"]) if exit_dt is not None else None

        def close_all(reason):
            nonlocal remaining
            legs.append((exit_dt, exit_px, remaining, reason))
            remaining = 0.0

        if exit_dt is None:
            break  # no next session: open at cutoff, handled below
        # 1 stop (all variants)
        if c <= stop:
            close_all("stop")
            break
        if variant == "0094":
            if not half_done and c >= target:
                legs.append((exit_dt, exit_px, 0.5, "half_2R"))
                remaining = 0.5
                half_done = True
            if half_done:   # AMBIGUITY A9: trail evaluated in the same week the half books
                v = sma20d.get(wend, np.nan)
                if np.isfinite(v):
                    trail = max(trail, v * (1 - TRAIL_PCT))
                if c < trail:
                    close_all("trail20d")
                    break
            if held_days >= CAP_WEEKS * 7:   # AMBIGUITY A10: calendar 13 weeks from fill
                close_all("time_cap")
                break
        elif variant == "P2":
            if not half_done and c >= target:
                legs.append((exit_dt, exit_px, 0.5, "half_2R"))
                remaining = 0.5
                half_done = True
            if half_done:
                v = sma20d.get(wend, np.nan)
                if np.isfinite(v):
                    trail = max(trail, v * (1 - TRAIL_PCT))
                if c < trail:
                    close_all("trail20d")
                    break
            # blow-off: armed MFE>=2.5R; new high vs prior highs since entry; close in lower third
            rng = wr["high"] - wr["low"]
            if (mfe_r >= 2.5 and not first and wr["high"] > prev_max_high and rng > 0
                    and (c - wr["low"]) < rng / 3.0):
                close_all("blowoff")
                break
            if mfe_r >= 2.0 and np.isfinite(wr["sma20w"]) and c < wr["sma20w"] * (1 - 0.04):
                close_all("wk20_trail")
                break
            if held_days >= 52 * 7:
                close_all("time_52w")
                break
        elif variant == "P":
            rng = wr["high"] - wr["low"]
            if (mfe_r >= 2.5 and not first and wr["high"] > prev_max_high and rng > 0
                    and (c - wr["low"]) < rng / 3.0 and remaining > 0.2 + 1e-9):
                legs.append((exit_dt, exit_px, 0.40, "blowoff_tranche"))
                remaining -= 0.40
            if c < wr["wsma"]:          # AMBIGUITY A17: SMA-break closes all non-limit shares
                close_all("sma44_break")
                break
        first = False
    if remaining > 1e-9:
        last_dt = d.index[-1]
        legs.append((last_dt, float(d.loc[last_dt, "close"]), remaining, "open_at_cutoff"))
    return legs


def build_trades(daily, cal, mem, variant, disc, grade_mode, log):
    n50w = load_n50()
    feats = {}
    sigs = []
    for c, d in daily.items():
        if len(d) < MIN_BARS:   # AMBIGUITY A12: total bars in the dataset
            continue
        w = weekly_features(d, n50w)
        feats[c] = w
        for k, r in w[w["signal"]].iterrows():
            sigs.append((k, c, float(r["crs_dist"])))
    S = pd.DataFrame(sigs, columns=["wk", "canon", "crs_dist"])
    # Grade A = top 5 by crs_dist per setup week, among ALL signals (membership not consulted at
    # ranking: repo-map 2.5 default). Tie-break: symbol ascending (AMBIGUITY A13).
    S = S.sort_values(["wk", "crs_dist", "canon"], ascending=[True, False, True])
    S["rank"] = S.groupby("wk").cumcount() + 1
    S["grade"] = np.where(S["rank"] <= 5, "A", "B")
    if grade_mode == "A":
        S = S[S["grade"] == "A"]
    data_end = max(d.index[-1] for d in daily.values())
    trades = []
    busy_until: dict[str, pd.Timestamp] = {}
    # process signals in setup-week order (one position per name: a name is busy until its exit)
    for _, s in S.sort_values(["wk", "rank"]).iterrows():
        c = s["canon"]
        d, w = daily[c], feats[c]
        fill_dt, entry = find_fill(d, w, s["wk"], 0.20 if disc else None)
        if fill_dt is None:
            continue
        if fill_dt < ENTRY_START or fill_dt > ENTRY_END:
            continue
        if not is_member(mem, c, fill_dt):   # AMBIGUITY A8: gate on the fill day
            continue
        if c in busy_until and fill_dt <= busy_until[c]:   # AMBIGUITY A14: exit-day re-entry barred
            continue
        sw = w.loc[s["wk"]]
        stop = float(sw["low"])
        if disc:
            stop = max(stop, entry * 0.90)
        if entry - stop <= 0:
            continue
        legs = simulate_exit(d, w, s["wk"], fill_dt, entry, stop, variant, data_end)
        R = entry - stop
        r_mult = sum(f * (px - entry) / R for (_, px, f, _) in legs)
        exit_dt = legs[-1][0]
        busy_until[c] = exit_dt
        adv20 = d["turnover"].rolling(20, min_periods=1).mean()
        a_in = adv20[adv20.index < fill_dt]
        adv_e = float(a_in.iloc[-1]) if len(a_in) else np.nan
        # per-share net R with per-leg costs (costs on a notional of 1 share; tier by ADV only)
        cost_in = entry * leg_cost(adv_e, 0)
        net = -cost_in
        for (dt, px, f, _) in legs:
            a_out = adv20[adv20.index < dt]
            adv_x = float(a_out.iloc[-1]) if len(a_out) else np.nan
            net += f * (px - entry - px * leg_cost(adv_x, 0))
        mult_e = float(d.loc[fill_dt, "mult"])
        trades.append(dict(
            canon=c, symbol_at_entry=d.loc[fill_dt, "symbol"], grade=s["grade"],
            crs_rank=int(s["rank"]), crs_dist=s["crs_dist"],
            signal_week=f"{int(s['wk'])//100}-W{int(s['wk'])%100:02d}", signal_week_end=sw["wend"].date(),
            entry_date=fill_dt.date(), entry=entry, stop=stop,
            entry_raw=entry / mult_e, stop_raw=stop / mult_e,
            wsma_sig=float(sw["wsma"]), ext_vs_sma=entry / float(sw["wsma"]) - 1,
            risk_pct=R / entry,
            exit_date=exit_dt.date(), exit_px=legs[-1][1],
            exit_px_raw=legs[-1][1] / float(d.loc[exit_dt, "mult"]),
            reason=legs[-1][3], legs=json.dumps([(str(x[0].date()), round(x[1], 4), x[2], x[3])
                                                  for x in legs]),
            R=r_mult, R_net=net / R, R_final_leg=(legs[-1][1] - entry) / R,
            pct_move_final=legs[-1][1] / entry - 1,
        ))
    return pd.DataFrame(trades), S, feats


# ================================================================================================
# 4. CAPITAL BOOK (REPRODUCE §3.1, §3.5, §4) -- for a CAGR of record on this window
# ================================================================================================
def capital_book(daily, feats, S, mem, variant, disc, start=pd.Timestamp("2020-03-01"),
                 end=ENTRY_END):
    """Cash-constrained Rs10L book. Day-by-day; on each day fills are attempted in descending
    crs_dist among signals whose in-range open occurs that day (AMBIGUITY A18)."""
    # precompute candidate fills from the uncapped generator's logic
    cands = []
    for _, s in S.iterrows():
        c = s["canon"]
        d, w = daily[c], feats[c]
        fill_dt, entry = find_fill(d, w, s["wk"], 0.20 if disc else None)
        if fill_dt is None or fill_dt < start or fill_dt > end:
            continue
        if not is_member(mem, c, fill_dt):
            continue
        stop = float(w.loc[s["wk"], "low"])
        if disc:
            stop = max(stop, entry * 0.90)
        if entry <= stop:
            continue
        cands.append((fill_dt, -s["crs_dist"], c, entry, stop, s["wk"]))
    cands.sort()
    by_day: dict = {}
    for x in cands:
        by_day.setdefault(x[0], []).append(x)
    days = [d for d in sorted(set().union(*[set(v.index) for v in daily.values()]))
            if start <= d]
    cash = EQ0
    pos = {}      # canon -> dict(shares, entry, legs(list of pending (date, px, frac)), ...)
    eq_curve = []
    closes = {c: v["close"] for c, v in daily.items()}
    adv20 = {c: v["turnover"].rolling(20, min_periods=1).mean().shift(1) for c, v in daily.items()}
    last_px = {}
    for day in days:
        # 1) pending exit legs scheduled for today
        for c in list(pos):
            p = pos[c]
            while p["legs"] and p["legs"][0][0] <= day:
                dt, px, frac, _ = p["legs"].pop(0)
                sh = int(round(p["shares0"] * frac)) if p["legs"] else p["shares"]
                sh = min(sh, p["shares"])
                notional = sh * px
                cash += notional * (1 - leg_cost(adv20[c].get(dt, np.nan), notional))
                p["shares"] -= sh
            if p["shares"] <= 0 or not p["legs"]:
                if p["shares"] > 0:   # safety
                    cash += p["shares"] * last_px.get(c, p["entry"])
                del pos[c]
        # 2) equity at previous close for sizing
        mtm = sum(p["shares"] * last_px.get(c, p["entry"]) for c, p in pos.items())
        equity = cash + mtm
        for (fd, negc, c, entry, stop, wk) in by_day.get(day, []):
            if c in pos:
                continue
            sh = int(np.floor(equity * RISK_PCT / (entry - stop)))
            if disc:
                sh = min(sh, int(np.floor(equity * 0.20 / entry)))
            a = adv20[c].get(day, np.nan)
            if np.isfinite(a) and a > 0:
                sh = min(sh, int(np.floor(MAX_ADV_PART * a / entry)))
            if sh <= 0:
                continue
            notional = sh * entry
            cost = notional * leg_cost(a, notional)
            if notional + cost > cash:
                continue
            cash -= notional + cost
            legs = simulate_exit(daily[c], feats[c], wk, day, entry, stop, variant, None)
            pos[c] = dict(shares=sh, shares0=sh, entry=entry,
                          legs=[(l[0], l[1], l[2], l[3]) for l in legs if l[3] != "open_at_cutoff"])
            if not pos[c]["legs"]:
                pos[c]["legs"] = [(daily[c].index[-1], legs[-1][1], legs[-1][2], "eos")]
        # 3) mark
        for c in pos:
            v = closes[c].get(day, np.nan)
            if np.isfinite(v):
                last_px[c] = v
        mtm = sum(p["shares"] * last_px.get(c, p["entry"]) for c, p in pos.items())
        eq_curve.append((day, cash + mtm))
        if day > end + pd.Timedelta(days=0):
            break
    e = pd.Series(dict(eq_curve)).sort_index()
    return e


def nav_metrics(e: pd.Series):
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    cagr = (e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1
    r = e.pct_change().dropna()
    sharpe = r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else np.nan
    dd = (e / e.cummax() - 1).min()
    yearly = e.groupby(e.index.year).last() / e.groupby(e.index.year).first().shift(0)
    ye = e.resample("YE").last()
    yr = ye.pct_change()
    yr.iloc[0] = ye.iloc[0] / e.iloc[0] - 1
    return dict(cagr=cagr, sharpe=sharpe, maxdd=dd, start=str(e.index[0].date()),
                end=str(e.index[-1].date()),
                yearly={int(k.year): float(v) for k, v in yr.items()})


# ================================================================================================
def main(membership="v2"):
    log: dict = {}
    amap, conflicts = load_alias_groups()
    log["alias_conflicts"] = conflicts
    mem = load_membership(membership, amap)
    universe = set(mem.keys())
    if os.environ.get("CLEANROOM_SOURCE") == "vendor":
        daily, cal = load_daily_vendor(universe, amap, log)
        membership_tag = membership + "_vendor"
    else:
        daily, cal = load_daily(universe, amap, log)
        membership_tag = membership + "_bhav"
    print(f"names with data: {len(daily)} / universe {len(universe)}; calendar {cal[0].date()}..{cal[-1].date()}")
    results = {}
    for variant, disc in [("P2", True)]:          # E1 rerun: only the variant under test
        for grade_mode in ["A", "ALL"]:
            tag = f"{variant}{'_disc' if disc else ''}_{grade_mode}_{membership_tag}"
            T, S, feats = build_trades(daily, cal, mem, variant, disc, grade_mode, log)
            T.to_csv(OUT / f"trades_{tag}.csv", index=False)
            print(tag, len(T), "trades; sumR", round(T["R"].sum(), 2) if len(T) else 0, flush=True)
            results[tag] = dict(n=len(T), sumR=float(T["R"].sum()),
                                reasons=T["reason"].value_counts().to_dict())
            if grade_mode == "A":
                e = capital_book(daily, feats, S, mem, variant, disc)
                e.to_csv(OUT / f"equity_{tag}.csv", header=["equity"])
                results[tag]["capital_book"] = nav_metrics(e)
                print("  capital book", results[tag]["capital_book"], flush=True)
    results["gap_dates"] = log.get("gap_dates")
    results["bhav_path"] = str(BHAV)
    (OUT / f"run_summary_{membership_tag}.json").write_text(json.dumps(results, indent=1, default=str))
    # CA log for audit
    pd.DataFrame(log["ca_events"], columns=["canon", "date", "factor", "kind"]).to_csv(
        OUT / f"ca_events_detected_{membership_tag}.csv", index=False)
    pd.DataFrame(log["stitch"], columns=["canon", "symbols", "action"]).to_csv(
        OUT / f"stitch_log_{membership_tag}.csv", index=False)
    return daily, mem, log


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "v2")
