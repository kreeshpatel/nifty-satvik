"""Clean-room rebuild of study 0001 (cross-sectional midcap momentum) from forward/specs/0001.md only.

Imports nothing from the repo. Reads data files with pandas/pickle/json. Plain, slow, explicit.
Every ambiguity resolution is tagged [A#] and listed in README.md.
"""
import json
import math
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path("C:/nifty-satvik/data")
OUT = Path(__file__).resolve().parent
START, END = pd.Timestamp("2017-01-01"), pd.Timestamp("2026-06-30")
MEMBERSHIP_FILE = DATA / "nifty500_membership.csv"  # [A1]

# screens
LIQ_MIN, HIST_MIN, PRICE_MIN, CIRC_THR, CIRC_MOVE = 5e7, 252, 10.0, 0.20, 0.195
MID_LO, MID_HI = 100, 250
# signal
SKIP = 21
L12, L6 = 252 - 21, 126 - 21
# book
TOP_N, KEEP_N, MAX_POS, EXPOSURE = 30, 45, 0.05, 1.0
ADV_PART, MIN_TRADE = 0.05, 0.0025
INIT_CAP = 1_000_000.0
STALE_DAYS = 10
LEG = 0.0003 + 0.0010  # brokerage + STT, both legs


def slip(adv, notional):
    """Per-leg slippage fraction by 20d ADV tier, +0.1% if notional > 0.5% of ADV."""
    if adv is None or not np.isfinite(adv):  # [A9]
        base, big = 0.0040, False
    else:
        if adv >= 50e7:
            base = 0.0005
        elif adv >= 5e7:
            base = 0.0022
        else:
            base = 0.0040
        big = notional > 0.005 * adv
    return base + (0.001 if big else 0.0)


# ---------------------------------------------------------------- 1. data
def load_prices():
    with open(DATA / "ohlcv.pkl", "rb") as f:
        pin = pickle.load(f)
    with open(DATA / "ohlcv_backfill.pkl", "rb") as f:
        bf = pickle.load(f)
    px = {k: v for k, v in pin.items()}
    for k, v in bf.items():
        if k not in px:  # pin never overwritten
            px[k] = v
    amap = json.load(open(DATA / "delisted_alias_map.json"))["aliases"]
    for old, spec in amap.items():
        new = spec["to"]
        if new not in px:
            print(f"alias {old}->{new}: successor missing, skipped", file=sys.stderr)
            continue
        s = px[new].copy()
        if "valid_until" in spec:
            s = s[s.index <= pd.Timestamp(spec["valid_until"])]  # [A2] inclusive
        px[old] = s  # overrides any other series for old symbol
    out = {}
    for k, v in px.items():
        d = v[["Open", "High", "Low", "Close", "Volume"]].astype(float).copy()
        d.index = pd.to_datetime(d.index).astype("datetime64[ns]")
        d = d.sort_index()
        out[k] = d
    return out


def load_membership():
    m = pd.read_csv(MEMBERSHIP_FILE, parse_dates=["from_date", "to_date"])
    per = {}
    for t, f, to in m[["ticker", "from_date", "to_date"]].itertuples(index=False):
        per.setdefault(t, []).append((f, to))
    return per


# ---------------------------------------------------------------- 2/3. per-ticker features
def features(df, periods):
    c, v = df["Close"], df["Volume"]
    tv = c * v
    f = pd.DataFrame(index=df.index)
    f["open"] = df["Open"]
    f["close"] = c
    f["adv"] = tv.rolling(20, min_periods=10).mean()
    f["turn63"] = tv.rolling(63, min_periods=31).median()
    f["bars"] = np.arange(1, len(df) + 1)
    pc = c.pct_change(fill_method=None)
    hit = (pc.abs() >= CIRC_MOVE).astype(float)  # [A5] NaN pct_change -> 0
    f["circ"] = hit.rolling(126, min_periods=63).mean()
    mem = pd.Series(False, index=df.index)
    for a, b in periods:
        mem |= (df.index >= a) & (df.index <= b)
    f["member"] = mem
    liq = f["turn63"] >= LIQ_MIN
    hist = f["bars"] >= HIST_MIN
    price = c >= PRICE_MIN
    circ_ok = ~(f["circ"] >= CIRC_THR)  # NaN circ -> comparison False -> ok=True [A6]
    f["elig"] = (mem & liq & hist & price & circ_ok).fillna(False).astype(bool)
    lr = np.log(c / c.shift(1))
    sig = lr.rolling(252, min_periods=126).std(ddof=1) * math.sqrt(252)
    for name, L in (("mr12", L12), ("mr6", L6)):
        mom = c.shift(SKIP) / c.shift(SKIP + L) - 1.0
        mr = mom / sig
        mr[~(sig > 0)] = np.nan
        mr[~f["elig"]] = np.nan
        f[name] = mr
    return f


def main():
    prices = load_prices()
    per = load_membership()
    feats = {}
    for t in sorted(prices):
        if t not in per:
            continue  # no membership period -> dropped
        f = features(prices[t], per[t])
        f = f[(f.index >= START) & (f.index <= END)]  # window cut after rolling features
        if len(f):
            feats[t] = f
    tickers = sorted(feats)
    print("tickers with membership and data:", len(tickers))

    def wide(col):
        return pd.DataFrame({t: feats[t][col] for t in tickers}).sort_index()

    elig = wide("elig").fillna(False).astype(bool)
    turn = wide("turn63")
    mr12, mr6 = wide("mr12"), wide("mr6")

    # size band among eligible only, descending turnover, method=first (column order = alphabetical) [A7]
    trank = turn.where(elig).rank(axis=1, ascending=False, method="first")
    mid = elig & (trank > MID_LO) & (trank <= MID_HI)

    def z(df):
        mu = df.mean(axis=1, skipna=True)
        sd = df.std(axis=1, skipna=True, ddof=1)  # [A8]
        return df.sub(mu, axis=0).div(sd, axis=0)

    waz = 0.5 * z(mr12) + 0.5 * z(mr6)
    nms = pd.DataFrame(np.where(waz >= 0, 1 + waz, 1 / (1 - waz)), index=waz.index, columns=waz.columns)
    nms = nms.where(waz.notna())

    # 4. rankable set
    ever_mid = [t for t in tickers if bool(mid[t].any())]
    print("ever-MID tickers:", len(ever_mid))
    rank = nms.where(elig & mid & np.isfinite(nms))[ever_mid]
    opn = wide("open")[ever_mid]
    cls = wide("close")[ever_mid]
    adv = wide("adv")[ever_mid]
    # panel = union of dates on which any ever-MID ticker has a price row [A3]
    has_row = cls.notna()
    dates = has_row.index[has_row.any(axis=1)]
    rank, opn, cls, adv = (x.reindex(dates) for x in (rank, opn, cls, adv))

    # rebalance dates: last panel session of each calendar month; skip final panel session
    s = pd.Series(dates, index=dates)
    reb = set(s.groupby([dates.year, dates.month]).max().values)
    reb.discard(dates[-1])

    O, C, ADV, R = opn.values, cls.values, adv.values, rank.values
    names = list(ever_mid)
    n = len(names)

    cash = INIT_CAP
    held = np.zeros(n, dtype=np.int64)
    mark = np.full(n, np.nan)
    absent = np.zeros(n, dtype=int)
    wts = {}  # name index -> target weight (standing)
    armed = False
    basis = {}  # i -> [entry_date, avg_cost_per_share incl. buy costs]
    trades, eq_rows = [], []
    prev_eq = INIT_CAP
    n_buy_fills = 0

    for di, d in enumerate(dates):
        if armed:
            # stale handling for held names with no quote today [A10]
            for i in np.nonzero(held > 0)[0]:
                if not (np.isfinite(O[di, i]) and O[di, i] > 0):
                    absent[i] += 1
                    if absent[i] >= STALE_DAYS:
                        q = held[i]
                        fill = mark[i]
                        proceeds = q * fill * (1 - LEG)
                        ed, ac = basis.pop(i)
                        trades.append((names[i], ed, d, q, ac, fill, "stale", proceeds - q * ac))
                        cash += proceeds
                        held[i] = 0
                        absent[i] = 0
                else:
                    absent[i] = 0
            equity = prev_eq
            orders = []  # (i, delta, px, adv)
            cand = set(wts) | set(np.nonzero(held > 0)[0].tolist())
            for i in sorted(cand):
                px = O[di, i]
                if not (np.isfinite(px) and px > 0):
                    continue
                w = wts.get(i, 0.0)
                a = ADV[di, i]  # [A4] today's row ADV
                tgt = int(equity * w / px)
                if np.isfinite(a):
                    tgt = min(tgt, int(ADV_PART * a / px))
                tgt = max(tgt, 0)
                delta = tgt - held[i]
                if delta == 0:
                    continue
                full_exit = tgt == 0 and held[i] > 0
                if not full_exit and abs(delta * px) < MIN_TRADE * equity:
                    continue
                orders.append((i, delta, px, a))
            # sells first
            for i, delta, px, a in orders:
                if delta >= 0:
                    continue
                q = -delta
                fill = px * (1 - slip(a, q * px))
                proceeds = q * fill * (1 - LEG)
                cash += proceeds
                ed, ac = basis[i]
                reason = "exit" if q == held[i] else "trim"
                trades.append((names[i], ed, d, q, ac, fill, reason, proceeds - q * ac))
                held[i] -= q
                if held[i] == 0:
                    basis.pop(i)
            # buys second
            buys = [(i, delta, px, a) for i, delta, px, a in orders if delta > 0]
            if buys:
                total = 0.0
                for i, delta, px, a in buys:
                    fill1 = px * (1 + slip(a, 0.0))
                    total += delta * px * (1 + slip(a, delta * fill1)) * (1 + LEG)
                scale = min(1.0, cash / total) if total > 0 else 0.0
                for i, delta, px, a in buys:
                    q = int(delta * scale)
                    if q <= 0:  # [A11]
                        continue
                    fill1 = px * (1 + slip(a, 0.0))
                    fill = px * (1 + slip(a, q * fill1))
                    outlay = q * fill * (1 + LEG)
                    cash -= outlay
                    if i in basis:
                        ed, ac = basis[i]
                        basis[i] = [ed, (ac * held[i] + outlay) / (held[i] + q)]
                    else:
                        basis[i] = [d, outlay / q]
                    held[i] += q
                    n_buy_fills += 1
        # mark to market at close
        for i in range(n):
            if np.isfinite(C[di, i]):
                mark[i] = C[di, i]
        pos = held > 0
        equity_close = cash + float(np.nansum(held[pos] * mark[pos]))
        eq_rows.append((d, equity_close, cash, int(pos.sum())))
        prev_eq = equity_close
        # rebalance after close
        if d in reb:
            r = R[di]
            ok = np.nonzero(np.isfinite(r))[0]
            # descending rank, tie-break ticker alphabetical [A12]
            order = sorted(ok.tolist(), key=lambda i: (-r[i], names[i]))
            entrants = order[:TOP_N]
            tol = set(order[:KEEP_N])
            target = list(entrants)
            for i in sorted(np.nonzero(held > 0)[0].tolist(), key=lambda i: names[i]):  # [A13]
                if i in tol and i not in target:
                    target.append(i)
            target = target[:KEEP_N]
            new = {}
            if target:
                w = min(1.0 / len(target), MAX_POS) * EXPOSURE
                for i in target:
                    new[i] = w
            for i in np.nonzero(held > 0)[0].tolist():
                if i not in new:
                    new[i] = 0.0
            wts = new
            armed = True

    eq = pd.DataFrame(eq_rows, columns=["date", "equity", "cash", "n_positions"])
    tr = pd.DataFrame(trades, columns=["ticker", "entry_date", "exit_date", "qty", "entry", "exit", "reason", "pnl"])
    for col in ("entry_date", "exit_date"):
        tr[col] = pd.to_datetime(tr[col]).dt.strftime("%Y-%m-%d")
    eq["date"] = pd.to_datetime(eq["date"]).dt.strftime("%Y-%m-%d")

    E = eq["equity"].values
    dts = pd.to_datetime(eq["date"])
    years = (dts.iloc[-1] - dts.iloc[0]).days / 365.25
    cagr = (E[-1] / E[0]) ** (1 / years) - 1
    rets = pd.Series(E).pct_change().dropna().values
    sharpe = float(np.mean(rets) / np.std(rets) * math.sqrt(252))
    mdd = float(np.min(E / np.maximum.accumulate(E) - 1))
    first_trade = eq.loc[eq["n_positions"] > 0, "date"].iloc[0] if (eq["n_positions"] > 0).any() else None
    metrics = {
        "CAGR": cagr,
        "Sharpe": sharpe,
        "MaxDD": mdd,
        "n_trades": int(len(tr)),
        "n_trades_breakdown": {
            "sell_fill_rows_total": int(len(tr)),
            "full_exits": int((tr["reason"] == "exit").sum()),
            "trims": int((tr["reason"] == "trim").sum()),
            "stale": int((tr["reason"] == "stale").sum()),
            "buy_fills": int(n_buy_fills),
        },
        "start_equity": float(E[0]),
        "end_equity": float(E[-1]),
        "first_date": eq["date"].iloc[0],
        "last_date": eq["date"].iloc[-1],
        "first_date_with_positions": first_trade,
        "n_sessions": int(len(eq)),
        "n_rebalances": len(reb),
        "membership_file": str(MEMBERSHIP_FILE),
        "definitions": {
            "CAGR": "(E_end/E_start)^(1/years)-1, years=(last date - first date).days/365.25, E = closing equity curve over every panel session 2017-01-02..2026-06-29, starting at 1,000,000",
            "Sharpe": "mean(daily simple returns of closing equity)/std(ddof=0)*sqrt(252), all sessions incl. flat pre-trading ones, rf=0",
            "MaxDD": "min(E/cummax(E)-1)",
            "n_trades": "number of rows in trades.csv = every sell fill (full exit, trim, stale close)",
        },
    }
    tr.to_csv(OUT / "trades.csv", index=False)
    eq.to_csv(OUT / "equity.csv", index=False)
    with open(OUT / "metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
