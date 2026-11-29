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


FIELDS = ("stop0", "risk_at_entry_pct", "shares", "size_inr", "size_pct_book", "r_now", "r_partials_unrecorded",
          "pnl_inr", "pnl_basis", "bench_return_pct", "excess_return_pct", "bench_through", "sector", "grade")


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


def breakdowns(rows: list[dict]) -> dict:
    sc = scored(rows)

    def by(keyf):
        groups: dict[str, list] = {}
        for r in sc:
            groups.setdefault(str(keyf(r) or "—"), []).append(r)
        return [{"key": k, "n": len(v), "n_closed": sum(r["state"] == "EXITED" for r in v),
                 "expectancy_r": r_stats([r.get("r_now") for r in v])["expectancy_r"]}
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
