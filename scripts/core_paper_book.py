"""Core allocator PAPER book, PROVISIONAL (Build track item 3; owner 2026-12-03). Paper only. No trial. The weights
are provisional until the January pre-registration (RP-20 / RP-26) and are labelled so everywhere.

DESIGN D1 (owner, pre-stated)
  40% equity  = 20% Tata Nifty Midcap 150 Momentum 50 Index Fund, Direct Growth (AMFI 150738, the ST-01 fund)
              + 20% Motilal Oswal Nifty Midcap 150 Index Fund, Direct Growth (AMFI 147622: the lowest measured
                tracking difference among the Midcap 150 funds in #247's alt_leg_td, -0.28% a year)
  60% arbitrage = Kotak Arbitrage Fund, Direct Growth (AMFI 119771)
  Paper capital Rs 10,00,000, bought at the first NAV date on which all three funds have a NAV, strictly after the
  book's first run (the first run happens after the merge).

RULES (owner, pre-stated)
  rebalance  once a year on the anniversary (the first NAV date on or after start + 12k months), or on any NAV
             date when the equity share (both index funds / total) is outside 35%..45%; back to 20/20/60.
  new cash   (none in paper) goes to the most underweight leg first (allocate_new_cash).
  sells      redeem units oldest lot first (FIFO), as mutual funds require.
  tax        per lot. Equity funds: short-term 20% when held 12 months or less, long-term 12.5% above the
             Rs 1.25L exemption, which is tracked per financial year (April-March). Long-term means the redemption
             date is AFTER the purchase date plus 12 calendar months (not "more than 365 days": that miscounts
             across a 29 February, the RP-04 bug class). Cess 4% on the tax [assumed, config/tax_india_fy2627.yaml].
             Same-year set-off: a short-term loss offsets long-term gains; a long-term loss offsets long-term gains
             only; losses are not carried forward here [assumed].
             Arbitrage fund taxed as EQUITY (base, CA Q6 branch "equity"). The "debt" branch is shown beside it:
             arbitrage gains at the 30% slab plus cess, any holding period [assumed].
  costs      stamp duty 0.005% on purchases; STT 0.001% on equity-fund redemptions (config/tax_india_fy2627.yaml).
  tax paid   a financial year's tax is paid from the book's cash on its first NAV date after 31 March; cash may go
             negative (shown) [assumed].

OUTPUT results/core_paper_book.json: lots, units, NAVs, value, realised and unrealised gains, tax owed if everything
were sold today, after-tax NAV (both branches), the daily curve, the comparators (after-tax 60/40 from the ST-01
ledger, Nifty Midcap150 Momentum 50 TRI) rebased to the book's start, and this week's core instructions: "no action"
or the exact units to buy or sell per fund with the tax cost of each step.

NAV CROSS-CHECK (owner, 2026-12-03): AMFI's official NAV history report is fetched for the book's window and checks
api.mfapi.in on every date. A difference above 0.01% uses AMFI's NAV and flags the curve row; a NAV only AMFI has is
used as a flagged fallback; a NAV only mfapi has stands, flagged unchecked (reconcile_navs).

FAIL-OPEN: a fund without a NAV within 3 calendar days of the run date makes the book AMBER "data missing" and the
instructions say so instead of giving a trade.

    python scripts/core_paper_book.py [--date YYYY-MM-DD] [--no-write]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "core_paper_book.json"
LEDGER_6040 = ROOT / "forward" / "benchmark_60_40" / "ledger.jsonl"
MOM_TRI = ROOT / "diagnostics" / "research" / "benchmarks" / "tri" / "nifty_midcap150_momentum_50_tri.csv"
SCHEMA = 1

FUNDS = {"MOM50": 150738, "MID150": 147622, "ARB": 119771}
NAMES = {"MOM50": "Tata Nifty Midcap 150 Momentum 50 Index Fund - Direct Growth",
         "MID150": "Motilal Oswal Nifty Midcap 150 Index Fund - Direct Growth",
         "ARB": "Kotak Arbitrage Fund - Direct Growth"}
TARGET = {"MOM50": 0.20, "MID150": 0.20, "ARB": 0.60}
EQUITY_LEGS = ("MOM50", "MID150")
BAND = (0.35, 0.45)
CAPITAL = 1_000_000.0
STALE_DAYS = 3
LABEL = ("PROVISIONAL: design D1 weights are fixed only until the January pre-registration (RP-20 / RP-26). "
         "Paper only; no trial; no capital.")

STAMP, STT = 0.00005, 0.00001
STCG, LTCG, EXEMPTION, CESS, SLAB = 0.20, 0.125, 125_000.0, 0.04, 0.30


# ------------------------------------------------------------------------------------------------- tax rules
def fy_of(d) -> int:
    """Financial year by its ending calendar year: 2027-03-31 -> 2027, 2027-04-01 -> 2028."""
    d = pd.Timestamp(d)
    return d.year + 1 if d.month > 3 else d.year


def is_long_term(buy, sell) -> bool:
    """Held MORE than 12 months: the sale date is after the purchase date plus 12 calendar months."""
    return pd.Timestamp(sell) > pd.Timestamp(buy) + pd.DateOffset(months=12)


def tax_on(st: float, lt: float, debt: float = 0.0) -> float:
    """Tax for one financial year's realised gains: same-year set-off, the Rs 1.25L long-term exemption once,
    cess on top. debt = arbitrage gains under the debt branch, at the slab."""
    if st < 0:
        lt, st = lt + st, 0.0
    lt = max(lt, 0.0)
    return (STCG * st + LTCG * max(lt - EXEMPTION, 0.0) + SLAB * max(debt, 0.0)) * (1 + CESS)


# ------------------------------------------------------------------------------------------------- the book
class Book:
    def __init__(self):
        self.lots: dict[str, deque] = {f: deque() for f in FUNDS}     # [units, cost per unit, buy date]
        self.cash = 0.0
        self.realised: dict[int, dict] = {}                             # fy -> {st, lt, arb_st, arb_lt, arb}
        self.tax_paid: list[dict] = []
        self.trades: list[dict] = []

    def units(self, f) -> float:
        return sum(l[0] for l in self.lots[f])

    def value(self, nav: dict) -> float:
        return self.cash + sum(self.units(f) * nav[f] for f in FUNDS)

    def equity_share(self, nav: dict) -> float:
        inv = sum(self.units(f) * nav[f] for f in FUNDS)
        return sum(self.units(f) * nav[f] for f in EQUITY_LEGS) / inv if inv > 0 else float("nan")

    def _r(self, fy) -> dict:
        return self.realised.setdefault(fy, {"st": 0.0, "lt": 0.0, "arb": 0.0, "arb_st": 0.0, "arb_lt": 0.0})

    def buy(self, f, value, nav, d, why=""):
        if value <= 0:
            return
        units = value * (1 - STAMP) / nav
        self.lots[f].append([units, value / units, str(pd.Timestamp(d).date())])
        self.cash -= value
        self.trades.append({"date": str(pd.Timestamp(d).date()), "fund": f, "side": "BUY", "units": round(units, 4),
                            "nav": nav, "value": round(value, 2), "why": why})

    def sell_units(self, f, units, nav, d, why="", dry=False) -> dict:
        """FIFO redemption. Returns {proceeds, st, lt} (gains in rupees). dry=True computes without changing."""
        q = [list(l) for l in self.lots[f]]
        left, st, lt = units, 0.0, 0.0
        i = 0
        while left > 1e-9 and i < len(q):
            take = min(left, q[i][0])
            g = take * (nav * (1 - STT) - q[i][1])
            if is_long_term(q[i][2], d):
                lt += g
            else:
                st += g
            q[i][0] -= take
            left -= take
            i += 1
        sold = units - left
        out = {"units": sold, "proceeds": sold * nav * (1 - STT), "st": st, "lt": lt}
        if dry:
            return out
        self.lots[f] = deque(l for l in q if l[0] > 1e-9)
        self.cash += out["proceeds"]
        r = self._r(fy_of(d))
        if f == "ARB":
            r["arb"] += st + lt
            r["arb_st"] += st
            r["arb_lt"] += lt
        else:
            r["st"] += st
            r["lt"] += lt
        self.trades.append({"date": str(pd.Timestamp(d).date()), "fund": f, "side": "SELL", "units": round(sold, 4),
                            "nav": nav, "value": round(out["proceeds"], 2), "st_gain": round(st, 2),
                            "lt_gain": round(lt, 2), "why": why})
        return out

    def fy_tax(self, fy, branch="equity", extra=None) -> float:
        r = dict(self.realised.get(fy) or {"st": 0.0, "lt": 0.0, "arb": 0.0, "arb_st": 0.0, "arb_lt": 0.0})
        for k, v in (extra or {}).items():
            r[k] = r.get(k, 0.0) + v
        if branch == "equity":
            return tax_on(r["st"] + r["arb_st"], r["lt"] + r["arb_lt"])
        return tax_on(r["st"], r["lt"], debt=r["arb"])

    def settle_before(self, d):
        """Pay every finished financial year's tax (equity branch) on the first NAV date after its 31 March."""
        for fy in sorted(self.realised):
            if fy < fy_of(d) and not any(t["fy"] == fy for t in self.tax_paid):
                tax = self.fy_tax(fy)
                self.cash -= tax
                self.tax_paid.append({"fy": fy, "date": str(pd.Timestamp(d).date()), "tax": round(tax, 2)})

    def rebalance_trades(self, nav: dict, d) -> list[dict]:
        """The trades that bring the book back to TARGET at these NAVs (sells first, FIFO), without doing them."""
        total = self.value(nav)
        out = []
        for f in FUNDS:
            cur = self.units(f) * nav[f]
            tgt = TARGET[f] * total
            if cur > tgt + 1.0:
                u = (cur - tgt) / nav[f]
                g = self.sell_units(f, u, nav[f], d, dry=True)
                out.append({"fund": f, "side": "SELL", "units": u, "value": u * nav[f], "st": g["st"], "lt": g["lt"]})
        cash_after = self.cash + sum(t["value"] * (1 - STT) for t in out)
        need = {f: TARGET[f] * total - self.units(f) * nav[f] for f in FUNDS}
        buys = {f: v for f, v in need.items() if v > 1.0}
        scale = min(1.0, cash_after / sum(buys.values())) if buys else 1.0
        for f, v in buys.items():
            out.append({"fund": f, "side": "BUY", "units": v * scale * (1 - STAMP) / nav[f], "value": v * scale})
        return out

    def do_rebalance(self, nav, d, why):
        for t in self.rebalance_trades(nav, d):
            if t["side"] == "SELL":
                self.sell_units(t["fund"], t["units"], nav[t["fund"]], d, why)
        for t in self.rebalance_trades(nav, d):
            if t["side"] == "BUY":
                self.buy(t["fund"], t["value"], nav[t["fund"]], d, why)


def allocate_new_cash(book: Book, amount: float, nav: dict) -> list[tuple[str, float]]:
    """New money goes to the most underweight leg first, then the next, until every leg is at target or the money
    is spent; any remainder is split by target weight. Returns [(fund, rupees)]. (No new cash in paper.)"""
    total = book.value(nav) + amount
    gaps = sorted(((TARGET[f] * total - book.units(f) * nav[f], f) for f in FUNDS), reverse=True)
    out, left = [], amount
    for gap, f in gaps:
        if left <= 0 or gap <= 0:
            continue
        x = min(gap, left)
        out.append((f, x))
        left -= x
    if left > 1e-9:
        out += [(f, left * TARGET[f]) for f in FUNDS]
    return out


# ------------------------------------------------------------------------------------------------- the run
def nav_frame(navs: dict) -> pd.DataFrame:
    """{fund: [(date, nav)]} -> one row per date any fund priced, each fund forward-filled from its last NAV."""
    cols = {f: pd.Series({pd.Timestamp(d): float(v) for d, v in navs.get(f) or []}, dtype=float).sort_index()
            for f in FUNDS}
    df = pd.DataFrame(cols).sort_index()
    return df.ffill()


def drift_breach(share: float) -> bool:
    return share < BAND[0] or share > BAND[1]


def run(navs: dict, start_after: str, run_date: str, *, comparators: dict | None = None,
        nav_check: dict | None = None) -> dict:
    """Pure. Replays the book from its start to the latest NAV date. Deterministic: same inputs, same output."""
    df = nav_frame(navs)
    last_seen = {f: (str(max(pd.Timestamp(d) for d, _ in navs[f]).date()) if navs.get(f) else None) for f in FUNDS}
    missing = [f for f in FUNDS if last_seen[f] is None or
               (pd.Timestamp(run_date) - pd.Timestamp(last_seen[f])).days > STALE_DAYS]
    base = {"schema_version": SCHEMA, "label": LABEL, "provisional": True, "design": "D1",
            "funds": {f: {"amfi": FUNDS[f], "name": NAMES[f], "target": TARGET[f]} for f in FUNDS},
            "capital_inr": CAPITAL, "start_after": start_after, "run_date": run_date,
            "nav_last_date": last_seen, "data_missing": missing,
            "status": "AMBER" if missing else "GREEN"}
    if nav_check is not None:
        base["nav_check"] = {k: v for k, v in nav_check.items() if k != "flags_by_date"}
    flags_by_date = (nav_check or {}).get("flags_by_date", {})
    full = df.dropna()
    days = full[full.index > pd.Timestamp(start_after)]
    if days.empty:
        return dict(base, state="PENDING_START", start=None,
                    instructions={"action": "none", "text": "Book not started: waiting for the first NAV date after "
                                  f"{start_after} on which all three funds have a NAV."})
    start = days.index[0]
    b = Book()
    b.cash = CAPITAL
    nav0 = days.iloc[0].to_dict()
    for f in FUNDS:
        b.buy(f, TARGET[f] * CAPITAL, nav0[f], start, "initial purchase")
    k, curve, rebal = 1, [], []
    last = days.index[-1]
    instr = None
    for d, row in days.iterrows():
        nav = row.to_dict()
        b.settle_before(d)
        why = None
        if d >= start + pd.DateOffset(months=12 * k):
            why = f"anniversary {k}"
            while d >= start + pd.DateOffset(months=12 * k):
                k += 1
        elif d > start and drift_breach(b.equity_share(nav)):
            why = f"drift: equity {100 * b.equity_share(nav):.1f}% outside 35-45%"
        if d == last:                              # this week's instruction is read BEFORE the paper book trades
            instr = _instructions(b, nav, d, missing, why)
        if why:
            b.do_rebalance(nav, d, why)
            rebal.append({"date": str(d.date()), "why": why})
        curve.append(_mark(b, nav, d))
        if str(d.date()) in flags_by_date:
            curve[-1]["nav_flags"] = flags_by_date[str(d.date())]
    d, nav = days.index[-1], days.iloc[-1].to_dict()
    mark = curve[-1]
    lots = []
    for f in FUNDS:
        for u, c, bd in b.lots[f]:
            g = u * (nav[f] * (1 - STT) - c)
            lots.append({"fund": f, "buy_date": bd, "units": round(u, 4), "cost_per_unit": round(c, 4),
                         "nav": nav[f], "value": round(u * nav[f], 2), "unrealised_gain": round(g, 2),
                         "term_if_sold_today": "long" if is_long_term(bd, d) else "short"})
    out = dict(base, state="RUNNING", start=str(start.date()), as_of=str(d.date()),
               holdings={f: {"units": round(b.units(f), 4), "nav": nav[f], "value": round(b.units(f) * nav[f], 2),
                             "weight": round(b.units(f) * nav[f] / mark["value"], 4)} for f in FUNDS},
               cash=round(b.cash, 2), lots=lots, trades=b.trades, rebalances=rebal, tax_paid=b.tax_paid,
               realised_by_fy={str(fy): {k2: round(v, 2) for k2, v in r.items()} for fy, r in sorted(b.realised.items())},
               mark=mark, curve=curve,
               instructions=instr,
               comparators=_comparators(comparators or {}, curve))
    return out


def _liquidation_tax(b: Book, nav, d, branch) -> float:
    fy = fy_of(d)
    extra = {"st": 0.0, "lt": 0.0, "arb": 0.0, "arb_st": 0.0, "arb_lt": 0.0}
    for f in FUNDS:
        g = b.sell_units(f, b.units(f), nav[f], d, dry=True)
        if f == "ARB":
            extra["arb"] += g["st"] + g["lt"]
            extra["arb_st"] += g["st"]
            extra["arb_lt"] += g["lt"]
        else:
            extra["st"] += g["st"]
            extra["lt"] += g["lt"]
    return b.fy_tax(fy, branch, extra)


def _mark(b: Book, nav, d) -> dict:
    v = b.value(nav)
    owed = {br: _liquidation_tax(b, nav, d, br) for br in ("equity", "debt")}
    unreal = sum(u * (nav[f] * (1 - STT) - c) for f in FUNDS for u, c, _ in b.lots[f])
    fy = fy_of(d)
    real = b.realised.get(fy) or {}
    return {"date": str(pd.Timestamp(d).date()), "value": round(v, 2), "equity_share": round(b.equity_share(nav), 4),
            "unrealised_gain": round(unreal, 2),
            "realised_gain_this_fy": round(sum(real.get(k, 0.0) for k in ("st", "lt", "arb")), 2),
            "tax_if_sold_today": round(owed["equity"], 2), "tax_if_sold_today_debt_branch": round(owed["debt"], 2),
            "after_tax_value": round(v - owed["equity"], 2), "after_tax_value_debt_branch": round(v - owed["debt"], 2)}


def _instructions(b: Book, nav, d, missing, why=None) -> dict:
    """At the latest NAV date, before the paper book trades: "no action", or the rebalance steps with the tax
    cost of each sell (the extra tax this financial year that the step adds)."""
    if missing:
        return {"action": "none", "text": "No instruction: NAV missing or stale for " + ", ".join(missing) +
                " (data missing). Re-check after the next NAV."}
    share = b.equity_share(nav)
    if not why:
        return {"action": "none", "text": f"No action. Equity share {100 * share:.1f}% (band 35-45%); next "
                "rebalance at the anniversary.", "equity_share": round(share, 4)}
    steps = []
    fy = fy_of(d)
    for t in b.rebalance_trades(nav, d):
        if t["side"] == "SELL":
            extra = ({"arb_st": t["st"], "arb_lt": t["lt"]} if t["fund"] == "ARB" else {"st": t["st"], "lt": t["lt"]})
            cost = b.fy_tax(fy, "equity", extra) - b.fy_tax(fy, "equity")
        else:
            cost = 0.0
        steps.append({"fund": t["fund"], "amfi": FUNDS[t["fund"]], "side": t["side"], "units": round(t["units"], 3),
                      "value": round(t["value"], 2), "tax_cost": round(cost, 2)})
    return {"action": "rebalance", "text": f"Rebalance to 20/20/60 ({why}; equity share {100 * share:.1f}%).",
            "steps": steps, "equity_share": round(share, 4)}


def _comparators(c: dict, curve: list) -> dict:
    """Each comparator rebased to 100 on the book's start date, read on or before each curve date."""
    out = {}
    if not curve:
        return out
    d0 = curve[0]["date"]
    for name, series in c.items():
        s = sorted(series)
        def on(d):
            v = [x for dd, x in s if dd <= d]
            return v[-1] if v else None
        b0 = on(d0)
        if not b0:
            out[name] = {"available": False}
            continue
        out[name] = {"available": True, "rows": [{"date": p["date"], "index": round(100 * on(p["date"]) / b0, 3)}
                                                 for p in curve if on(p["date"])]}
    out["book_after_tax"] = {"available": True, "rows": [{"date": p["date"], "index": round(
        100 * p["after_tax_value"] / curve[0]["after_tax_value"], 3)} for p in curve]}
    return out


# ------------------------------------------------------------------------------------------------- I/O
def fetch_navs(code: int, session=None):
    """[(date, nav)] from api.mfapi.in (a mirror of AMFI's daily NAV file; the source forward/benchmark_60_40 uses).
    One polite request per fund. None when unreachable."""
    import requests
    try:
        r = (session or requests).get(f"https://api.mfapi.in/mf/{code}", timeout=60,
                                      headers={"User-Agent": "nifty-satvik-core-paper/1.0"})
        j = r.json()
        return [(str(pd.to_datetime(x["date"], format="%d-%m-%Y").date()), float(x["nav"])) for x in j.get("data") or []]
    except Exception as exc:  # noqa: BLE001 - unreachable: the book goes AMBER, it does not guess
        print(f"::warning::NAV fetch failed for {code} ({type(exc).__name__}: {exc})", flush=True)
        return None


NAV_TOL = 0.0001          # 0.01%: owner, 2026-12-03


def fetch_amfi(codes, start: str, end: str, session=None, sleep=None):
    """{code: [(date, nav)]} from AMFI's own NAV history report (portal.amfiindia.com), the official daily NAV file
    that api.mfapi.in mirrors. Fetched in <= 90-day windows, one request each, >= 1.1 s apart; parsed in memory,
    nothing written. None when unreachable."""
    import time

    import requests
    sleep = sleep or time.sleep
    want, out = {str(c) for c in codes}, {int(c): [] for c in codes}
    lo, hi = pd.Timestamp(start), pd.Timestamp(end)
    try:
        while lo <= hi:
            to = min(hi, lo + pd.Timedelta(days=89))
            r = (session or requests).get(
                "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx",
                params={"frmdt": lo.strftime("%d-%b-%Y"), "todt": to.strftime("%d-%b-%Y")},
                timeout=120, headers={"User-Agent": "nifty-satvik-core-paper/1.0"})
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            for line in r.text.splitlines():
                x = line.split(";")
                if len(x) >= 8 and x[0].strip() in want:
                    try:
                        out[int(x[0])].append((str(pd.to_datetime(x[-1].strip(), format="%d-%b-%Y").date()),
                                               float(x[-2])))
                    except ValueError:
                        continue
            lo = to + pd.Timedelta(days=1)
            sleep(1.1)
    except Exception as exc:  # noqa: BLE001 - the mfapi series stands alone, flagged
        print(f"::warning::AMFI NAV history unreachable ({type(exc).__name__}: {exc})", flush=True)
        return None
    return out


def reconcile_navs(mf: dict, amfi: dict | None, window_start: str) -> tuple[dict, dict]:
    """Pure. AMFI's official file cross-checks api.mfapi.in on every date from window_start on. Where both have a NAV
    and they differ by more than 0.01%, AMFI's is used and the date is flagged; where only AMFI has one, AMFI's is
    used (flagged as a fallback); where only mfapi has one, mfapi's stands, flagged as unchecked. Before window_start
    the mfapi series is used as is (the book never reads it)."""
    ws = pd.Timestamp(window_start)
    out, flags, compared, mism = {}, {}, 0, []
    for f, code in FUNDS.items():
        m = {d: v for d, v in (mf.get(f) or [])}
        a = {d: v for d, v in ((amfi or {}).get(code) or [])} if amfi is not None else {}
        merged = {}
        for d in sorted(set(m) | set(a)):
            if pd.Timestamp(d) < ws or amfi is None:
                if d in m:
                    merged[d] = m[d]
                continue
            if d in m and d in a:
                compared += 1
                rel = abs(a[d] / m[d] - 1) if m[d] else float("inf")
                merged[d] = a[d]
                if rel > NAV_TOL:
                    mism.append({"fund": f, "date": d, "mfapi": m[d], "amfi": a[d], "rel_diff": round(rel, 8)})
                    flags.setdefault(d, []).append({"fund": f, "flag": "mfapi differs from AMFI; AMFI used"})
            elif d in a:
                merged[d] = a[d]
                flags.setdefault(d, []).append({"fund": f, "flag": "AMFI only (mfapi missing); AMFI used"})
            else:
                merged[d] = m[d]
                flags.setdefault(d, []).append({"fund": f, "flag": "mfapi only; AMFI file had no NAV (unchecked)"})
        out[f] = sorted(merged.items())
    check = {"primary": "api.mfapi.in", "cross_check": "AMFI NAV history report (portal.amfiindia.com)",
             "tolerance": NAV_TOL, "amfi_reachable": amfi is not None, "window_start": str(ws.date()),
             "compared": compared, "mismatches": mism, "flags_by_date": flags}
    return out, check


def load_comparators() -> dict:
    out = {}
    if LEDGER_6040.exists():
        rows = [json.loads(x) for x in LEDGER_6040.read_text(encoding="utf-8").splitlines() if x.strip()]
        out["after_tax_60_40_st01"] = [(r["friday"], float(r["after_tax_nav"])) for r in rows if r.get("after_tax_nav")]
    if MOM_TRI.exists():
        t = pd.read_csv(MOM_TRI)
        out["midcap150_momentum50_tri"] = [(str(d)[:10], float(v)) for d, v in zip(t["date"], t["tri"]) if v == v]
    return out


def write(doc: dict, path: Path = OUT) -> None:
    Path(path).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from nq.data import trading_calendar as TC
    run_date = a.date or str(TC.today_ist())
    try:
        prior = json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - first run
        prior = {}
    start_after = prior.get("start_after") or run_date          # fixed by the first run after the merge
    navs = {}
    for f, code in FUNDS.items():
        x = fetch_navs(code)
        navs[f] = [(d, v) for d, v in (x or []) if d <= run_date]
    win = str((pd.Timestamp(start_after) - pd.Timedelta(days=10)).date())
    amfi = fetch_amfi(FUNDS.values(), win, run_date)
    if amfi is not None:
        amfi = {c: [(d, v) for d, v in s if d <= run_date] for c, s in amfi.items()}
    navs, check = reconcile_navs(navs, amfi, win)
    doc = run(navs, start_after, run_date, comparators=load_comparators(), nav_check=check)
    print(json.dumps({k: doc.get(k) for k in ("state", "status", "start", "as_of", "data_missing", "instructions")} |
                     {"mark": doc.get("mark"), "nav_check": doc.get("nav_check")}, indent=1, ensure_ascii=False))
    if not a.no_write:
        write(doc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
