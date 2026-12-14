"""Risk-aware measures for the issued-calls record (Research page). Display-only: no engine input changes.

Every value is reproduced from committed artifacts with the engine's own rules, cited inline:

  sizing   the call record is the UNCAPPED signal ledger, sized on a FIXED Rs 10L base (not compounding):
           shares = min(EQ0 * RISK / (entry - stop0), EQ0 * MAX_NOTIONAL / entry)
           scripts/run_bhanushali_weekly_rank.py:1308 (sizing_eq = _EQ0 if uncapped), :1385-1390;
           EQ0 = 1,000,000 (run_bhanushali_faithful.py:27), RISK = 0.02 (run_bhanushali_sixstep.py:46),
           MAX_NOTIONAL = 0.20 and MAX_RISK = 0.10 (LIVE_DISCIPLINE, run_bhanushali_cron.py:91).
  stop0    the initial stop = max(card stop, entry * (1 - MAX_RISK)) — the card stop is the signal-week low and
           the engine floors the risk at 10% (weekly_rank.py:1349-1407). Not persisted by the ledger.
  R        closed: the ledger's r_multiple (it already includes partial exits).
           open:   marked at the latest close. The ledger does not record partial exits of OPEN trades. If the
                   close is at or above +2R, the +2R tranche (40% at exactly +2R, weekly_rank.py:1008-1060) has
                   certainly been booked, so R = 0.40*2 + 0.60*(close - entry)/risk0. Otherwise R is the plain
                   mark and the row is flagged `r_partials_unrecorded` (a +2R touch that has since faded, or a
                   pattern tranche, would be missed).
  Rs P&L   closed: the ledger's net_pnl (after costs). open: shares * (close - entry), before costs.
  bench    Nifty Midcap 150 TRI (diagnostics/research/benchmarks/tri/nifty_midcap_150_tri.csv, daily), from the
           fill date to the exit (or the record's as-of date). A window ending after the TRI's last date has no
           benchmark (None) rather than a clipped one.
"""
from __future__ import annotations

import bisect
import csv
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TRI_FILE = ROOT / "diagnostics" / "research" / "benchmarks" / "tri" / "nifty_midcap_150_tri.csv"
BENCH_6040 = ROOT / "forward" / "benchmark_60_40" / "ledger.jsonl"

EQ0, RISK, MAX_NOTIONAL, MAX_RISK = 1_000_000.0, 0.02, 0.20, 0.10
TP1_FRAC, TP1_R = 0.40, 2.0
READY_CLOSED = 40          # scripts/bhanushali_review_scorecard.py:41 (READY_CLOSED), prereg_swing.md §10.2
BOOT_N, BOOT_SEED, BOOT_CI = 10_000, 20261129, 0.90


STATUTORY_FILE = ROOT / "models" / "bhanushali_weekly" / "statutory_charges.json"
BROKERAGE_PCT = 0.03          # config.py BROKERAGE_PCT (0.0003) as a percent — GST applies to it


def load_statutory(path: Path = STATUTORY_FILE) -> dict:
    import json
    return json.loads(Path(path).read_text(encoding="utf-8"))


def statutory_adjustment(buy_notional: float, sell_notionals: list[float], rates: dict) -> float:
    """Charges the engine's cost model omits, in rupees (positive = cost): exchange transaction, SEBI and IPFT
    fees on both legs, GST on brokerage + those fees, stamp duty on the buy, and the DP charge per sell.
    Brokerage and STT themselves are already in the engine's net."""
    turnover = float(buy_notional) + sum(float(x) for x in sell_notionals)
    pct = lambda k: float(rates.get(k, 0.0)) / 100.0  # noqa: E731
    exch, sebi, ipft = turnover * pct("exchange_txn_pct"), turnover * pct("sebi_fee_pct"), turnover * pct("ipft_pct")
    brok = turnover * BROKERAGE_PCT / 100.0
    gst = (brok + exch + sebi + ipft) * pct("gst_pct")
    stamp = float(buy_notional) * pct("stamp_duty_buy_pct")
    dp = float(rates.get("dp_charge_per_sell_inr", 0.0)) * len([x for x in sell_notionals if x > 0])
    return round(exch + sebi + ipft + gst + stamp + dp, 2)


# ── per call ──────────────────────────────────────────────────────────────────────────────────────────
def stop0(entry: float, card_stop: float | None) -> float:
    floor = entry * (1.0 - MAX_RISK)
    return max(float(card_stop), floor) if card_stop is not None else floor


def shares_at(entry: float, s0: float) -> float:
    by_risk = EQ0 * RISK / (entry - s0) if entry > s0 else float("inf")
    return min(by_risk, EQ0 * MAX_NOTIONAL / entry)


def open_r(entry: float, s0: float, close: float) -> tuple[float, bool]:
    """(R marked at the close, partials_unrecorded)."""
    risk0 = entry - s0
    if risk0 <= 0:
        return 0.0, True
    plain = (close - entry) / risk0
    if plain >= TP1_R:
        return TP1_FRAC * TP1_R + (1.0 - TP1_FRAC) * plain, False
    return plain, True


def load_tri(path: Path = TRI_FILE) -> list[tuple[str, float]]:
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            return [(r["date"][:10], float(r["tri"])) for r in csv.DictReader(fh) if r.get("tri")]
    except Exception:  # noqa: BLE001 - no TRI file = no benchmark column
        return []


def tri_on(tri: list[tuple[str, float]], day: str) -> float | None:
    """The TRI close on `day`, else the last close before it; None before the series starts."""
    dates = [d for d, _ in tri]
    i = bisect.bisect_right(dates, day) - 1
    return tri[i][1] if i >= 0 else None


def bench_return_pct(tri, start: str, end: str) -> float | None:
    if not tri or end > tri[-1][0] or start < tri[0][0]:
        return None
    a, b = tri_on(tri, start), tri_on(tri, end)
    return round((b / a - 1.0) * 100.0, 2) if a and b else None


def call_fields(row: dict, fill: dict | None, as_of: str, tri) -> dict:
    """The risk-aware fields of one issued-call row (all None unless filled)."""
    out = {k: None for k in FIELDS}
    if fill is None or row.get("fill_price") is None:
        return out
    en = float(row["fill_price"])
    s0 = stop0(en, row.get("stop"))
    sh = shares_at(en, s0)
    size = sh * en
    out.update(stop0=round(s0, 2), risk_at_entry_pct=round((en - s0) / en * 100.0, 2),
               shares=round(sh, 4), size_inr=round(size, 0), size_pct_book=round(size / EQ0 * 100.0, 2))
    closed = row.get("state") == "EXITED"
    if closed:
        out["r_now"] = row.get("r_multiple")
        out["pnl_inr"] = fill.get("net_pnl")
        out["ledger_net_pnl"] = fill.get("net_pnl")
        out["pnl_basis"] = "net of costs (ledger)"
        end = row.get("exit_date") or as_of
    else:
        px = row.get("last_price")
        if px is not None:
            r, unrec = open_r(en, s0, float(px))
            out["r_now"], out["r_partials_unrecorded"] = round(r, 2), unrec
            out["pnl_inr"] = round(sh * (float(px) - en), 2)
            out["pnl_basis"] = "marked at the latest close, before costs"
        end = as_of
    b = bench_return_pct(tri, row["entry_date"], end)
    out["bench_return_pct"] = b
    pr = row.get("price_return_pct")
    out["excess_return_pct"] = round(pr - b, 2) if (b is not None and pr is not None) else None
    out["bench_through"] = tri[-1][0] if tri else None
    return out


ACCOUNTING_FIELDS = ("accounting_basis", "stop0_source", "sh0", "risk0_inr", "blended_exit", "gross_pnl_inr",
                     "engine_cost_inr", "engine_net_inr", "statutory_inr", "net_inr", "dividends_inr", "net_total_inr",
                     "realised_net_inr", "unrealised_gross_inr", "r_gross", "r_net", "win", "excluded",
                     "capital_inr", "tranches_n", "ledger_net_pnl", "rule10")
FIELDS = ("stop0", "risk_at_entry_pct", "shares", "size_inr", "size_pct_book", "r_now", "r_partials_unrecorded",
          "pnl_inr", "pnl_basis", "bench_return_pct", "excess_return_pct", "bench_through", "sector", "grade") + ACCOUNTING_FIELDS


# ── aggregates ────────────────────────────────────────────────────────────────────────────────────────
def bootstrap_mean_ci(values, n: int = BOOT_N, seed: int = BOOT_SEED, ci: float = BOOT_CI):
    """Percentile bootstrap of the mean; fixed seed, so the interval is reproducible."""
    v = np.asarray([float(x) for x in values], dtype=float)
    if len(v) < 2:
        return None
    rng = np.random.default_rng(seed)
    means = v[rng.integers(0, len(v), size=(n, len(v)))].mean(axis=1)
    lo, hi = np.quantile(means, [(1 - ci) / 2, 1 - (1 - ci) / 2])
    return [round(float(lo), 3), round(float(hi), 3)]


def r_stats(rs) -> dict:
    """Expectancy (mean R) with a 90% bootstrap interval, win rate, average win/loss R, profit factor."""
    rs = [float(r) for r in rs if r is not None]
    wins, losses = [r for r in rs if r > 0], [r for r in rs if r <= 0]
    gross_loss = -sum(losses)
    return {
        "n": len(rs),
        "expectancy_r": round(sum(rs) / len(rs), 3) if rs else None,
        "expectancy_ci90": bootstrap_mean_ci(rs),
        "win_rate_pct": round(len(wins) / len(rs) * 100.0, 1) if rs else None,
        "avg_win_r": round(sum(wins) / len(wins), 3) if wins else None,
        "avg_loss_r": round(sum(losses) / len(losses), 3) if losses else None,
        "profit_factor": round(sum(wins) / gross_loss, 3) if gross_loss > 0 else None,
    }


def _mean(v):
    v = [float(x) for x in v if x is not None]
    return round(sum(v) / len(v), 2) if v else None


def scored(rows):
    """Filled rows that may be scored: corporate-action-pending rows are left out, as in the averages."""
    return [r for r in rows if r.get("state") in ("FILLED", "EXITED") and not r.get("corporate_action_pending")]


def loss_overshoot(closed: list[dict]) -> dict:
    """How far losing calls overshoot the designed -1R. The engine's stop is checked on the weekly close and
    fills at Monday's open, so a loss carries the weekend gap. Measured over every closed loss and over the
    pure stop exits (exit_reason 'stop'), whose designed loss is exactly -1R."""
    losses = [float(r["r_now"]) for r in closed if r.get("r_now") is not None and float(r["r_now"]) <= 0]
    stops = [float(r["r_now"]) for r in closed if r.get("exit_reason") == "stop" and r.get("r_now") is not None]
    avg = lambda v: round(sum(v) / len(v), 3) if v else None  # noqa: E731
    al, ast = avg(losses), avg(stops)
    return {"designed_r": -1.0, "n_losses": len(losses), "avg_loss_r": al,
            "overshoot_r": round(-1.0 - al, 3) if al is not None else None,
            "n_stop_exits": len(stops), "avg_stop_exit_r": ast,
            "stop_gap_cost_r": round(-1.0 - ast, 3) if ast is not None else None,
            "finding": "0105: intraday stops were tested and cut the edge"}


def risk_summary(rows: list[dict]) -> dict:
    sc = scored(rows)
    closed = [r for r in sc if r["state"] == "EXITED"]
    pnl = [r.get("pnl_inr") for r in sc if r.get("pnl_inr") is not None]
    deployed = sum(float(r["size_inr"]) for r in sc if r.get("size_inr"))
    n_closed = len(closed)
    return {
        "closed": r_stats([r.get("r_now") for r in closed]),
        "all": r_stats([r.get("r_now") for r in sc]),
        "pnl_inr": round(sum(float(x) for x in pnl), 0) if pnl else None,
        "deployed_inr": round(deployed, 0),
        "return_on_deployed_pct": round(sum(float(x) for x in pnl) / deployed * 100.0, 2) if deployed and pnl else None,
        "avg_excess_closed_pct": _mean([r.get("excess_return_pct") for r in closed]),
        "avg_excess_all_pct": _mean([r.get("excess_return_pct") for r in sc]),
        "n_excess_closed": sum(r.get("excess_return_pct") is not None for r in closed),
        "n_excess_all": sum(r.get("excess_return_pct") is not None for r in sc),
        "n_closed": n_closed, "ready_closed": READY_CLOSED, "too_early": n_closed < READY_CLOSED,
        "loss_overshoot": loss_overshoot(closed),
        "open_partials_unrecorded": sum(bool(r.get("r_partials_unrecorded")) for r in sc if r["state"] == "FILLED"),
        "ca_pending_excluded": sum(bool(r.get("corporate_action_pending")) for r in rows),
        "bootstrap": {"resamples": BOOT_N, "seed": BOOT_SEED, "interval": BOOT_CI, "method": "percentile, mean R"},
        "sizing": "uncapped signal ledger on a fixed Rs 10L base: min(2% risk, 20% notional) per call",
    }


def has_hybrid(rows: list[dict]) -> bool:
    """A record written before hybrid R (2026-12-03) carries no hybrid fields; its summaries stay as they were."""
    return any("r_hybrid" in r for r in rows)


def breakdowns(rows: list[dict]) -> dict:
    sc = scored(rows)

    def by(keyf):
        groups: dict[str, list] = {}
        for r in sc:
            groups.setdefault(str(keyf(r) or "—"), []).append(r)
        return [{"key": k, "n": len(v), "n_closed": sum(r["state"] == "EXITED" for r in v),
                 "expectancy_r": r_stats([r.get("r_now") for r in v])["expectancy_r"],
                 **({"expectancy_r_hybrid": r_stats([r.get("r_hybrid") for r in v if r.get("r_hybrid") is not None])["expectancy_r"]}
                    if has_hybrid(rows) else {})}
                for k, v in sorted(groups.items())]

    return {"month": by(lambda r: str(r["issued_date"])[:7]), "grade": by(lambda r: r.get("grade")),
            "sector": by(lambda r: r.get("sector")),
            "sector_note": "sector is a static label (config.py SECTOR_MAP), not point-in-time"}


def equity_curve(rows: list[dict], as_of: str, tri, bench_6040: list[dict]) -> dict:
    """Cumulative P&L of the call record on its Rs 10L sizing base, indexed to 100 at the first call's entry.

    A step curve: realised P&L (ledger net_pnl) books on each exit date; open calls are marked at the latest
    close on the as-of date (no daily price history is committed for the whole record). Uncapped: positions can
    overlap beyond the base. The TRI is indexed to 100 on the same start; the 60/40 forward record starts on its
    own first Friday at the call record's level that day.
    """
    sc = scored(rows)
    if not sc:
        return {"start": None, "record": [], "tri": [], "bench_6040": []}
    start = min(r["entry_date"] for r in sc)
    events: dict[str, float] = {}
    for r in sc:
        if r["state"] == "EXITED" and r.get("pnl_inr") is not None:
            d = r.get("exit_date") or as_of
            events[d] = events.get(d, 0.0) + float(r["pnl_inr"])
    open_mtm = sum(float(r["pnl_inr"]) for r in sc if r["state"] == "FILLED" and r.get("pnl_inr") is not None)
    cum, record = 0.0, [{"date": start, "value": 100.0}]
    for d in sorted(events):
        cum += events[d]
        record.append({"date": d, "value": round((EQ0 + cum) / EQ0 * 100.0, 2)})
    record.append({"date": as_of, "value": round((EQ0 + cum + open_mtm) / EQ0 * 100.0, 2), "marked": True})
    t0 = tri_on(tri, start) if tri else None
    tri_pts = [{"date": d, "value": round(v / t0 * 100.0, 2)} for d, v in tri if t0 and start <= d <= as_of]

    def level_on(day):
        prior = [p for p in record if p["date"] <= day]
        return prior[-1]["value"] if prior else 100.0

    b = sorted([x for x in bench_6040 or [] if x.get("friday") and x.get("pre_tax_nav")], key=lambda x: x["friday"])
    b_pts = []
    if b:
        base_lvl, base_nav = level_on(b[0]["friday"]), float(b[0]["pre_tax_nav"])
        b_pts = [{"date": x["friday"], "value": round(base_lvl * float(x["pre_tax_nav"]) / base_nav, 2)} for x in b]
    return {"start": start, "record": record, "tri": tri_pts, "tri_through": tri[-1][0] if tri else None,
            "bench_6040": b_pts, "bench_6040_start": b[0]["friday"] if b else None,
            "method": "step: realised P&L at each exit, open calls marked at the latest close; Rs 10L base, uncapped"}


# ── trade-accounting standard (owner 2026-11-29) ─────────────────────────────────────────────────────────────
def _held_at(tranches: list[dict], sh0: float, day: str) -> float:
    """Shares still held at the START of `day` (a tranche sold on the ex-date itself no longer gets that dividend
    only if sold before it; exits are at the open, so a same-day sale is treated as sold)."""
    return sh0 - sum(t["shares"] for t in tranches if t["date"] <= day)


def _tri_excess(tri, entry_date: str, tranches: list[dict], end: str, remaining_frac: float, price_ret: float | None):
    """Benchmark over the exact days held, tranche-weighted: each tranche's share of the original size earns the
    TRI from the entry to its own exit date; the remainder to `end`. None when any leg ends after the TRI."""
    legs = [(t["fraction_of_original"], t["date"]) for t in tranches] + ([(remaining_frac, end)] if remaining_frac > 1e-9 else [])
    tot = 0.0
    for w, d in legs:
        b = bench_return_pct(tri, entry_date, d)
        if b is None:
            return None, None
        tot += w * b
    return round(tot, 2), (round(price_ret - tot, 2) if price_ret is not None else None)


def apply_accounting(rows: list[dict], tranches: dict[str, dict] | None, rates: dict, dividends: dict, tri,
                     as_of: str) -> dict:
    """Per filled row, the standard's fields. Uses results/call_tranches.json when present (exact: every tranche,
    the engine's stop0 and sh0); otherwise the ledger (rounded prices, last-tranche only), labelled 'ledger'.
    Returns {'basis', 'est_engine_cost_frac', 'rule10': [...]} for the record."""
    tranches = tranches or {}
    # measured engine round-trip cost fraction, from closed no-partial ledger rows (gross from prices - net_pnl)
    fr = []
    for r in rows:
        if r.get("state") == "EXITED" and r.get("exit_reason") in ("stop", "sma_break") and r.get("ledger_net_pnl") is not None \
                and r.get("shares") and r.get("exit_price") and r.get("fill_price"):
            gross = float(r["shares"]) * (float(r["exit_price"]) - float(r["fill_price"]))
            fr.append((gross - float(r["ledger_net_pnl"])) / (float(r["shares"]) * float(r["fill_price"])))
    est_cost = sorted(fr)[len(fr) // 2] if fr else 0.0
    rule10, used_tr = [], 0
    for r in rows:
        for k in ACCOUNTING_FIELDS:
            if k not in ("ledger_net_pnl",):
                r[k] = None
        if r.get("state") not in ("FILLED", "EXITED") or r.get("fill_price") is None:
            continue
        if (r.get("fill_restated") or {}).get("mode") == "outcome_lost":
            r["excluded"] = "outcome not recorded"             # filled, but no exit or mark exists (owner 2026-12-14)
            continue
        tid = f"{r['ticker']}:{r['entry_date']}"
        t = tranches.get(tid)
        divs = [(d, a) for d, a in dividends.get(r["ticker"], []) if r["entry_date"] < d <= (r.get("exit_date") or as_of)]
        if t:
            used_tr += 1
            sh0, en, st0 = float(t["sh0"]), float(t["entry"]), float(t["stop0"])
            trs = t["tranches"]
            sold = sum(x["shares"] for x in trs)
            blended = (sum(x["shares"] * x["price"] for x in trs) / sold) if sold > 0 else None
            gross_real = sum(x["gross"] for x in trs)
            eng_cost = float(t["engine_cost_entry"]) + sum(x["engine_cost"] for x in trs)
            unreal = float(t.get("unrealised_gross") or 0.0)
            rem = float(t.get("remaining_shares") or 0.0)
            stat = statutory_adjustment(sh0 * en, [x["shares"] * x["price"] for x in trs], rates)
            div_inr = sum(a * _held_at(trs, sh0, d) for d, a in divs)
            if r["state"] == "EXITED":
                eng_net = gross_real - eng_cost
                gross = gross_real
            else:   # open: realised tranches + the remainder marked at the close, before its exit costs
                eng_net = gross_real + unreal - eng_cost
                gross = gross_real + unreal
            r.update(accounting_basis="tranches", stop0_source="engine", sh0=round(sh0, 4),
                     risk0_inr=round((en - st0) * sh0, 2), blended_exit=None if blended is None else round(blended, 4),
                     tranches_n=len(trs), realised_net_inr=round(gross_real - (eng_cost if r["state"] == "EXITED" else
                                                                               float(t["engine_cost_entry"]) * (sold / sh0) + sum(x["engine_cost"] for x in trs)), 2),
                     unrealised_gross_inr=round(unreal, 2), r_gross=round(gross / ((en - st0) * sh0), 3))
            if r["state"] == "EXITED" and t.get("ledger_net_pnl") is not None and not t.get("card_exit_override"):
                d_p = round(eng_net - float(t["ledger_net_pnl"]), 2)
                d_r = round(r["r_gross"] - float(t.get("ledger_r") or 0.0), 3)
                r["rule10"] = {"d_pnl": d_p, "d_r": d_r, "ok": abs(d_p) <= 1.0 and abs(d_r) <= 0.011}
                if not r["rule10"]["ok"]:
                    rule10.append({"trade_id": tid, "engine_net": round(eng_net, 2), "ledger_net_pnl": t["ledger_net_pnl"],
                                   "r_recomputed": r["r_gross"], "ledger_r": t.get("ledger_r")})
            excl = None
            rem_frac = rem / sh0 if sh0 else 0.0
            bpct, xs = _tri_excess(tri, r["entry_date"], trs, as_of if r["state"] == "FILLED" else (r.get("exit_date") or as_of),
                                   rem_frac, r.get("price_return_pct"))
        else:
            sh0 = float(r.get("shares") or 0.0)
            en, st0 = float(r["fill_price"]), float(r.get("stop0") or r["fill_price"])
            r.update(accounting_basis="ledger", stop0_source="card", sh0=round(sh0, 4), risk0_inr=round((en - st0) * sh0, 2),
                     tranches_n=None)
            if r["state"] == "EXITED":
                ex = float(r["exit_price"]) if r.get("exit_price") is not None else en
                # the ledger's net_pnl includes every tranche; its exit price is only the LAST one, so gross is
                # net + the measured round-trip engine cost (a partial trade's gross from prices would miss its tranches)
                eng_cost = sh0 * en * est_cost
                eng_net = float(r["ledger_net_pnl"]) if r.get("ledger_net_pnl") is not None else sh0 * (ex - en) - eng_cost
                gross = eng_net + eng_cost
                stat = statutory_adjustment(sh0 * en, [sh0 * ex], rates)
                r["blended_exit"] = None                 # partials unrecorded: the ledger's exit is the LAST tranche
                r["r_gross"] = r.get("r_multiple")
            else:
                last = float(r["last_price"]) if r.get("last_price") is not None else en
                gross = sh0 * (last - en)
                eng_cost = sh0 * en * est_cost           # round trip at the measured median engine cost (estimate)
                eng_net = gross - eng_cost
                stat = statutory_adjustment(sh0 * en, [sh0 * last], rates)
                r["r_gross"] = r.get("r_now")
                r["unrealised_gross_inr"] = round(gross, 2)
            div_inr = sum(a * sh0 for d, a in divs)       # on all shares: the ledger does not say when tranches sold
            bpct, xs = r.get("bench_return_pct"), r.get("excess_return_pct")
            excl = "partial exits unrecorded (open)" if (r["state"] == "FILLED" and r.get("r_partials_unrecorded")) else None
        net = eng_net - stat
        r.update(gross_pnl_inr=round(gross, 2), engine_cost_inr=round(eng_cost, 2), engine_net_inr=round(eng_net, 2),
                 statutory_inr=round(stat, 2), net_inr=round(net, 2), dividends_inr=round(div_inr, 2),
                 net_total_inr=round(net + div_inr, 2), capital_inr=round(sh0 * en, 2),
                 r_net=round((net + div_inr) / r["risk0_inr"], 3) if r.get("risk0_inr") else None,
                 win=(net + div_inr) > 0, bench_return_pct=bpct, excess_return_pct=xs)
        if r.get("corporate_action_pending"):
            excl = "corporate action pending"
        r["excluded"] = excl
    return {"basis": "tranches" if used_tr else "ledger", "trades_with_tranches": used_tr,
            "est_engine_cost_frac": round(est_cost, 6), "rule10_mismatches": rule10}


# ── hybrid R (owner 2026-12-03: the primary measure; IDEA-26 / #244 definition) ─────────────────────────────────
HYBRID_FIELDS = ("atr13_signal", "r_unit_hybrid", "r_hybrid", "r_excess_hybrid", "designed_r_flag")
ATR_WEEKS = 13


def weekly_atr13_at(dates, h, l, c, entry_date: str) -> float | None:
    """Weekly true-range ATR(13), in price units, over the completed ISO weeks strictly before the entry week, so its
    last week is the signal week. Same definition as diag_sizing_cluster_2026_12.weekly_atr13 (#244)."""
    import pandas as pd
    dts = pd.DatetimeIndex(dates).normalize()
    if not len(dts):
        return None
    iso = dts.isocalendar()
    key = iso["year"].to_numpy() * 100 + iso["week"].to_numpy()
    df = pd.DataFrame({"k": key, "h": np.asarray(h, float), "l": np.asarray(l, float), "c": np.asarray(c, float)})
    w = df.groupby("k", sort=True).agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
    pc = w["c"].shift(1)
    tr = np.maximum(w["h"] - w["l"], np.maximum((w["h"] - pc).abs(), (w["l"] - pc).abs()))
    atr = tr.rolling(ATR_WEEKS).mean()
    e = pd.Timestamp(entry_date).isocalendar()
    prior = atr[atr.index < int(e[0]) * 100 + int(e[1])]
    if prior.empty or not np.isfinite(prior.iloc[-1]):
        return None
    return float(prior.iloc[-1])


def apply_hybrid(rows: list[dict], atr13: dict[str, float | None]) -> None:
    """Per filled row: hybrid R = net R x (entry - stop0) / max(entry - stop0, 1.0 x weekly ATR13 at the signal week).
    Designed R (r_net) stays as it is. Excess hybrid R = hybrid R - Midcap 150 TRI return over the same days x
    fill / unit. A designed R whose stop sits inside one ATR is flagged. Display/reporting only: no fill, stop or
    size changes. `atr13` maps the row id to its ATR; a row the panel no longer carries keeps the value it had."""
    for r in rows:
        for k in HYBRID_FIELDS:
            if k != "atr13_signal":
                r[k] = None
        if r.get("state") not in ("FILLED", "EXITED") or r.get("fill_price") is None or not r.get("sh0"):
            continue
        a = atr13.get(r["id"]) if r["id"] in atr13 else r.get("atr13_signal")
        r["atr13_signal"] = None if a is None else round(float(a), 4)
        en = float(r["fill_price"])
        rps = float(r["risk0_inr"]) / float(r["sh0"]) if r.get("risk0_inr") else None
        if rps is None or rps <= 0:
            continue
        unit = max(rps, float(a)) if a else rps
        r["r_unit_hybrid"] = round(unit, 4)
        rn = r.get("r_net") if r.get("r_net") is not None else r.get("r_now")
        if rn is not None:
            r["r_hybrid"] = round(float(rn) * rps / unit, 3)
            b = r.get("bench_return_pct")
            r["r_excess_hybrid"] = round(r["r_hybrid"] - float(b) / 100.0 * en / unit, 3) if b is not None else None
        r["designed_r_flag"] = ("stop distance < 1 ATR" if a and rps < float(a) else
                                ("ATR unavailable: hybrid = designed" if not a else None))


def hybrid_reconciliation(rows: list[dict]) -> dict | None:
    """One table for the filled calls (owner 2026-12-03): designed R and hybrid R, each gross and net, for closed,
    open and all. Gross = r_gross (engine-cost ledger R before statutory charges and dividends); net = r_net (all
    charges, incl. dividends). Hybrid = the same R x (entry - stop0) / r_unit_hybrid. None for a pre-hybrid record."""
    if not has_hybrid(rows):
        return None
    sc = [r for r in rows if r.get("state") in ("FILLED", "EXITED") and r.get("r_unit_hybrid")]

    def scale(r):
        return (float(r["risk0_inr"]) / float(r["sh0"])) / float(r["r_unit_hybrid"])

    def cell(rs, f):
        v = [f(r) for r in rs]
        v = [x for x in v if x is not None]
        return {"n": len(v), "mean": round(sum(v) / len(v), 3) if v else None}

    def block(rs):
        return {"designed_gross": cell(rs, lambda r: None if r.get("r_gross") is None else float(r["r_gross"])),
                "designed_net": cell(rs, lambda r: None if r.get("r_net") is None else float(r["r_net"])),
                "hybrid_gross": cell(rs, lambda r: None if r.get("r_gross") is None else float(r["r_gross"]) * scale(r)),
                "hybrid_net": cell(rs, lambda r: None if r.get("r_hybrid") is None else float(r["r_hybrid"]))}
    head = [r for r in sc if r.get("net_inr") is not None and not r.get("excluded")]
    return {"closed": block([r for r in sc if r["state"] == "EXITED"]),
            "open": block([r for r in sc if r["state"] == "FILLED"]), "all": block(sc),
            # the population of the headline (accounting_summary "all"): filled calls not excluded from the averages
            "headline_population": block(head),
            "note": "RP-06's -0.35 is hybrid R on a designed-gross basis (the ledger R before statutory charges; open "
                    "calls marked at the last close without their partial exits; all 39 calls). The Research headline "
                    "(#257) is hybrid R on the net basis (all charges, incl. dividends), over the calls not excluded "
                    "from the averages (corporate action pending or partial exits unrecorded are left out)."}


def accounting_summary(rows: list[dict]) -> dict:
    """Headline under the standard: NET (all charges, incl. dividends) is the headline; gross and engine-cost net
    beside it. Equal-weighted (mean net R per trade) and capital-weighted (net rupees / capital deployed)."""
    sc = [r for r in rows if r.get("state") in ("FILLED", "EXITED") and r.get("net_inr") is not None and not r.get("excluded")]
    closed = [r for r in sc if r["state"] == "EXITED"]

    def block(rs):
        net = sum(float(r["net_total_inr"]) for r in rs)
        cap = sum(float(r["capital_inr"]) for r in rs)
        rr = [float(r["r_net"]) for r in rs if r.get("r_net") is not None]
        wins = [r for r in rs if r.get("win")]
        gw = sum(float(r["net_total_inr"]) for r in wins); gl = -sum(float(r["net_total_inr"]) for r in rs if not r.get("win"))
        hy = [float(r["r_hybrid"]) for r in rs if r.get("r_hybrid") is not None]
        ex = [float(r["r_excess_hybrid"]) for r in rs if r.get("r_excess_hybrid") is not None]
        hyb = ({"expectancy_r_hybrid": round(sum(hy) / len(hy), 3) if hy else None,
                "expectancy_hybrid_ci90": bootstrap_mean_ci(hy),
                "expectancy_r_excess_hybrid": round(sum(ex) / len(ex), 3) if ex else None, "n_excess_hybrid": len(ex)}
               if has_hybrid(rows) else {})
        return {"n": len(rs),
                # HEADLINE (owner 2026-12-03): hybrid R; designed (net) R and excess hybrid R beside it
                **hyb,
                "expectancy_r_net": round(sum(rr) / len(rr), 3) if rr else None,
                "expectancy_ci90": bootstrap_mean_ci(rr),
                "expectancy_r_gross": round(sum(float(r["r_gross"]) for r in rs if r.get("r_gross") is not None) / max(1, sum(r.get("r_gross") is not None for r in rs)), 3) if rs else None,
                "win_rate_pct": round(len(wins) / len(rs) * 100.0, 1) if rs else None,
                "avg_win_r": round(sum(float(r["r_net"]) for r in wins) / len(wins), 3) if wins else None,
                "avg_loss_r": round(sum(float(r["r_net"]) for r in rs if not r.get("win")) / max(1, len(rs) - len(wins)), 3) if len(rs) > len(wins) else None,
                "profit_factor": round(gw / gl, 3) if gl > 0 else None,
                "gross_inr": round(sum(float(r["gross_pnl_inr"]) for r in rs), 0),
                "engine_net_inr": round(sum(float(r["engine_net_inr"]) for r in rs), 0),
                "statutory_inr": round(sum(float(r["statutory_inr"]) for r in rs), 0),
                "dividends_inr": round(sum(float(r["dividends_inr"]) for r in rs), 0),
                "net_inr": round(net, 0), "capital_inr": round(cap, 0),
                "capital_weighted_return_pct": round(net / cap * 100.0, 3) if cap else None,
                "equal_weighted_return_pct": round(sum(float(r["net_total_inr"]) / float(r["capital_inr"]) for r in rs) / len(rs) * 100.0, 3) if rs else None,
                "avg_excess_pct": _mean([r.get("excess_return_pct") for r in rs]),
                "n_excess": sum(r.get("excess_return_pct") is not None for r in rs)}
    excluded = [r for r in rows if r.get("excluded")]
    return {"closed": block(closed), "all": block(sc),
            "excluded": {"n": len(excluded), "reasons": sorted({r["excluded"] for r in excluded})},
            "n_closed": len(closed), "ready_closed": READY_CLOSED, "too_early": len(closed) < READY_CLOSED,
            "headline": "net of all charges (engine cost model + statutory), incl. dividends",
            **({"headline_r": "hybrid R = net R x (entry - stop0) / max(entry - stop0, weekly ATR13 at the signal "
                              "week); designed R = net R on the stop distance alone"} if has_hybrid(rows) else {})}


def daily_curve(rows: list[dict], tranches: dict[str, dict], as_of: str, tri, bench_6040: list[dict]) -> dict | None:
    """The call record marked DAILY from results/call_tranches.json (owner 2026-11-29): on each session, realised
    tranches net of engine costs plus the remaining shares at that day's close (bhavcopy first, the cron's panel as
    a labelled fallback). Rs 10L base, uncapped, indexed to 100 at the first entry. None before the cron writes
    the tranches (the record then keeps the step curve)."""
    use = [(r, tranches[f"{r['ticker']}:{r['entry_date']}"]) for r in rows
           if r.get("state") in ("FILLED", "EXITED") and not r.get("excluded")
           and f"{r['ticker']}:{r.get('entry_date')}" in tranches and tranches[f"{r['ticker']}:{r['entry_date']}"].get("closes")]
    if not use:
        return None
    days = sorted({c[0] for _, t in use for c in t["closes"]} | {as_of})
    start = min(t["entry_date"] if "entry_date" in t else r["entry_date"] for r, t in use)
    days = [d for d in days if d >= start]
    vals = []
    for d in days:
        pnl = 0.0
        for r, t in use:
            ed = r["entry_date"]
            if d < ed:
                continue
            en, sh0 = float(t["entry"]), float(t["sh0"])
            sold = [x for x in t["tranches"] if x["date"] <= d]
            held = sh0 - sum(x["shares"] for x in sold)
            px = [c[1] for c in t["closes"] if c[0] <= d]
            mark = px[-1] if px else en
            pnl += sum(x["gross"] - x["engine_cost"] for x in sold) - float(t["engine_cost_entry"]) + held * (mark - en)
        vals.append({"date": d, "value": round((EQ0 + pnl) / EQ0 * 100.0, 3)})
    t0 = tri_on(tri, start) if tri else None
    tri_pts = [{"date": d, "value": round(v / t0 * 100.0, 2)} for d, v in tri if t0 and start <= d <= as_of]
    b = sorted([x for x in bench_6040 or [] if x.get("friday") and x.get("pre_tax_nav")], key=lambda x: x["friday"])
    b_pts = []
    if b:
        base = next((p["value"] for p in reversed(vals) if p["date"] <= b[0]["friday"]), 100.0)
        b_pts = [{"date": x["friday"], "value": round(base * float(x["pre_tax_nav"]) / float(b[0]["pre_tax_nav"]), 2)} for x in b]
    src = sorted({t.get("close_source", "panel") for _, t in use})
    return {"start": start, "record": vals, "tri": tri_pts, "tri_through": tri[-1][0] if tri else None,
            "bench_6040": b_pts, "bench_6040_start": b[0]["friday"] if b else None, "daily": True,
            "close_sources": src, "excluded_open_unrecorded": 0,
            "method": "daily: realised tranches net of engine costs + remaining shares at each close; Rs 10L base, uncapped"}


def r_curve(rows: list[dict], as_of: str) -> dict:
    """The call record's curve in R (owner 2026-11-30): cumulative NET R with equal risk per call. Closed calls add
    their final net R on the exit date; open calls are marked at the latest close (their current net R) on the
    as-of date. Corporate-action-pending calls are left out. A rupee NAV on a Rs 10L base overstated the swings:
    the call record holds every card at Rs 2L, often 15+ at once, so the record is not a capital book."""
    sc = [r for r in rows if r.get("state") in ("FILLED", "EXITED") and not r.get("corporate_action_pending")]
    # hybrid R first (owner 2026-12-03), then the designed net R, then the plain mark
    rv = lambda r: next((r.get(k) for k in ("r_hybrid", "r_net", "r_now") if r.get(k) is not None), None)  # noqa: E731
    sc = [r for r in sc if rv(r) is not None]
    if not sc:
        return {"start": None, "points": [], "max_dd_r": None, "current_dd_r": None, "n_closed": 0, "n_open": 0}
    start = min(r["entry_date"] for r in sc)
    ev: dict[str, float] = {}
    for r in sc:
        if r["state"] == "EXITED":
            d = r.get("exit_date") or as_of
            ev[d] = ev.get(d, 0.0) + float(rv(r))
    open_r = sum(float(rv(r)) for r in sc if r["state"] == "FILLED")
    cum, pts = 0.0, [{"date": start, "r": 0.0}]
    for d in sorted(ev):
        cum += ev[d]
        pts.append({"date": d, "r": round(cum, 3)})
    pts.append({"date": as_of, "r": round(cum + open_r, 3), "marked": True})
    peak, mdd = 0.0, 0.0
    for p in pts:
        peak = max(peak, p["r"]); mdd = min(mdd, p["r"] - peak)
    # closed calls only: open calls appear only on the as-of date, so a drawdown that mixes them in is an artefact
    # (closed losers booked on their exit dates, open winners all at once) until daily marks exist (owner 2026-11-30)
    cpeak, cmdd = 0.0, 0.0
    for p in pts[:-1]:
        cpeak = max(cpeak, p["r"]); cmdd = min(cmdd, p["r"] - cpeak)
    closed_total = sum(float(rv(r)) for r in sc if r["state"] == "EXITED")
    return {"start": start, "points": pts, "max_dd_r": round(mdd, 3), "max_dd_closed_r": round(cmdd, 3),
            # owner 2026-11-30: NO drawdown is displayed until daily marks exist (both variants inherit the bias of
            # closed losers on exit dates vs open calls on one date); the panel shows these two totals instead
            "closed_total_r": round(closed_total, 3), "open_marked_r": round(open_r, 3),
            "excluded_ca_pending": sum(1 for r in rows if r.get("state") in ("FILLED", "EXITED") and r.get("corporate_action_pending")), "current_dd_r": round(pts[-1]["r"] - peak, 3),
            "final_r": pts[-1]["r"], "n_closed": sum(r["state"] == "EXITED" for r in sc),
            "n_open": sum(r["state"] == "FILLED" for r in sc),
            **({"unit": "hybrid R"} if has_hybrid(rows) else {}),
            "method": ("cumulative hybrid R (net)" if has_hybrid(rows) else "cumulative net R")
                      + ", equal risk per call: closed at final net R on the exit date, open marked at the "
                      "latest close on the as-of date; corporate-action-pending calls left out"}
