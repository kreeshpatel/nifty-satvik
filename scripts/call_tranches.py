"""results/call_tranches.json — every tranche of every call-record trade, written by the weekly cron (owner
2026-11-29). OBSERVATION ONLY: it reads objects the engine already returns (the uncapped ledger `led_all`, the
management-event stream `event_log`, and the open-position state) and never feeds anything back.

Per trade:
  trade_id, ticker, entry_date, entry, stop0 (the engine's INITIAL stop), sh0 (ORIGINAL shares), risk0_inr =
  (entry - stop0) x sh0 (the R denominator, fixed at entry), adv20 at the fill (the cost tier),
  tranches [{date, price, shares, fraction_of_original, reason, gross, engine_cost}] — every partial book and
  the final exit; for an open trade, the remaining shares and the latest close.
  engine_cost_entry, gross_pnl, engine_net_pnl (gross - engine costs; for a closed trade this must equal the
  ledger's net_pnl — the consistency check), ledger_net_pnl, ledger_r, closes [[date, close]] from the fill to the
  exit (or as-of) for daily marking, close_source ('bhavcopy' | 'panel').

Engine cost model (scripts/run_bhanushali_sixstep.py:_cost_leg): brokerage + STT + ADV-tiered slippage per leg,
config.py BROKERAGE_PCT/STT_PCT and leg_slippage. Statutory charges are applied later, at display, from
models/bhanushali_weekly/statutory_charges.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
import ca_restate as CR  # noqa: E402

OUT_FILE = "call_tranches.json"
SCHEMA_VERSION = 1
EQ0, RISK, MAX_NOTIONAL = 1_000_000.0, 0.02, 0.20     # the uncapped ledger's fixed sizing base (weekly_rank:1308)


def sh0_of(entry: float, stop0: float) -> float:
    """Original shares on the uncapped ledger: min(2% risk, 20% notional) of the fixed Rs 10L base."""
    by_risk = EQ0 * RISK / (entry - stop0) if entry > stop0 else float("inf")
    return min(by_risk, EQ0 * MAX_NOTIONAL / entry)


def _d(x) -> str:
    return str(pd.Timestamp(x).date())


def _adv_at(s: dict | None, day: str) -> float:
    try:
        i = list(pd.DatetimeIndex(s["dates"]).strftime("%Y-%m-%d")).index(day)
        return float(s["adv20"][i])
    except Exception:  # noqa: BLE001 - unknown adv => the engine's own NaN path (small-cap tier)
        return float("nan")


def _closes(s: dict | None, start: str, end: str) -> list[list]:
    if not s:
        return []
    idx = pd.DatetimeIndex(s["dates"]).strftime("%Y-%m-%d")
    return [[d, round(float(c), 4)] for d, c in zip(idx, s["c"]) if start <= d <= end]


def trade_record(rec: dict, events: list[dict], *, open_state: dict | None, s: dict | None, as_of: str,
                 cost_leg, closes: list[list] | None = None) -> dict:
    """One trade from the engine's own objects. `cost_leg(adv, notional)` is the engine's per-leg cost fraction."""
    tkr, ed = rec["tkr"], _d(rec["entry_date"])
    fill = next((e for e in events if e.get("event_type") == "fill"), None)
    exit_ev = next((e for e in events if e.get("event_type") == "exit"), None)
    # the engine's EXACT fill (the ledger rounds entry/exit to 2 dp, which cannot meet a Rs 1 check)
    en = float(fill["price"]) if fill else float(rec["entry"])
    st0 = float(fill["stop_after"]) if fill and fill.get("stop_after") is not None else float(rec["stop0"])
    books = sorted([e for e in events if e.get("event_type") == "partial_book"], key=lambda e: e["event_seq"])
    if fill and fill.get("shares_after"):
        sh0 = float(fill["shares_after"])
    elif open_state and open_state.get("sh0"):
        sh0 = float(open_state["sh0"])
    else:
        sh0 = sh0_of(en, st0)
    risk0 = float(fill["risk0"]) if fill and fill.get("risk0") else en - st0
    if fill and fill.get("adv20") is not None:
        adv = float(fill["adv20"])
    elif open_state and open_state.get("adv") is not None:
        adv = float(open_state["adv"])
    else:
        adv = _adv_at(s, ed)
    tranches, held = [], sh0
    for e in books:
        after = float(e["shares_after"])
        sold = held - after
        px = float(e["price"])
        tranches.append({"date": e["event_date"], "price": round(px, 4), "shares": round(sold, 6),
                         "fraction_of_original": round(sold / sh0, 6), "reason": e.get("reason_code") or "partial",
                         "gross": round(sold * (px - en), 2), "engine_cost": round(sold * px * cost_leg(adv, sold * px), 2)})
        held = after
    closed = open_state is None
    if closed:
        px = float(exit_ev["price"]) if exit_ev else float(rec["exit_px"])
        xd = _d(rec["exit_date"])
        tranches.append({"date": xd, "price": round(px, 4), "shares": round(held, 6),
                         "fraction_of_original": round(held / sh0, 6), "reason": rec.get("reason") or "exit",
                         "gross": round(held * (px - en), 2), "engine_cost": round(held * px * cost_leg(adv, held * px), 2)})
        remaining, last = 0.0, None
    else:
        remaining = float(open_state.get("sh", held))
        last = closes[-1][1] if closes else None
    entry_cost = sh0 * en * cost_leg(adv, sh0 * en)
    gross_realised = sum(t["gross"] for t in tranches)
    cost_realised = sum(t["engine_cost"] for t in tranches)
    out = {
        "trade_id": f"{tkr}:{ed}", "ticker": tkr, "entry_date": ed, "entry": round(en, 4), "stop0": round(st0, 4),
        "sh0": round(sh0, 6), "risk0_inr": round((en - st0) * sh0, 2),
        "engine_risk0_inr": round(risk0 * sh0, 2),
        "exact_prices": bool(fill) and (exit_ev is not None or open_state is not None), "adv20": None if adv != adv else round(adv, 2),
        "status": "CLOSED" if closed else "OPEN", "tranches": tranches,
        "engine_cost_entry": round(entry_cost, 2),
        "gross_realised": round(gross_realised, 2),
        "engine_net_realised": round(gross_realised - cost_realised - (entry_cost if closed else entry_cost * (1 - remaining / sh0)), 2),
        "remaining_shares": round(remaining, 6), "last_close": last,
        "unrealised_gross": round(remaining * (last - en), 2) if (not closed and last is not None) else 0.0,
        "ledger_net_pnl": rec.get("net_pnl"), "ledger_r": rec.get("R"),
        "closes": closes or [],
    }
    if closed:
        out["gross_pnl"] = out["gross_realised"]
        out["engine_net_pnl"] = round(gross_realised - cost_realised - entry_cost, 2)
        out["engine_r"] = round(gross_realised / (risk0 * sh0), 3) if risk0 > 0 else None
        out["exit_date"] = _d(rec["exit_date"])
    return out


def bhavcopy_closes(tickers: list[str], start: str, end: str) -> tuple[dict[str, list[list]], str | None]:
    """{ticker: [[date, close]]} from the exchange's own bhavcopy (EQ series), or ({}, reason) when NSE refuses."""
    try:
        from nq.data import bhavcopy as B
        B.backfill(start, end)
        df = B.load()
        df = df[(df["series"] == "EQ") & df["symbol"].isin(tickers)]
        df = df[(df["date"].astype(str) >= start) & (df["date"].astype(str) <= end)]
        out: dict[str, list[list]] = {}
        for t, g in df.sort_values("date").groupby("symbol"):
            out[t] = [[str(d)[:10], round(float(c), 4)] for d, c in zip(g["date"], g["close"])]
        return out, None
    except Exception as exc:  # noqa: BLE001 - NSE refusing is a labelled fallback, never an abort
        return {}, f"{type(exc).__name__}: {exc}"


def build(led_all: list[dict], event_log: list[dict], open_positions: dict, P: dict, as_of: str, cost_leg,
          use_bhavcopy: bool = True, ca_events: dict | None = None) -> dict:
    by_trade: dict[str, list[dict]] = {}
    for e in event_log or []:
        if e.get("trade_id"):
            by_trade.setdefault(e["trade_id"], []).append(e)
    items = [(r, None) for r in led_all or []] + [(p["rec"], p) for p in (open_positions or {}).values() if p.get("rec")]
    tickers = sorted({r["tkr"] for r, _ in items})
    start = min((_d(r["entry_date"]) for r, _ in items), default=as_of)
    bhav, why = bhavcopy_closes(tickers, start, as_of) if use_bhavcopy else ({}, "not requested")
    trades, sources = [], {}
    for rec, st in items:
        tkr, ed = rec["tkr"], _d(rec["entry_date"])
        end = as_of if st is not None else _d(rec["exit_date"])
        s = (P or {}).get(tkr)
        panel = _closes(s, ed, end)
        # raw exchange closes before a vendor-restated bonus/split ex-date go onto the post-event basis the entry,
        # stop and share count already use (scripts/ca_restate.py; fault row 33: TECHM 1:1 bonus ex 2026-11-30)
        ev = (ca_events or {}).get(tkr)
        bc = CR.restate_closes([c for c in bhav.get(tkr, []) if ed <= c[0] <= end], ev)
        # bhavcopy first; the panel (vendor, adjusted) when NSE refused or disagrees by > 5% on the last day
        # (an unadjusted bonus/split in the raw exchange series)
        use_bc = bool(bc) and (not panel or abs(bc[-1][1] / panel[-1][1] - 1.0) <= 0.05)
        closes = bc if use_bc else panel
        sources[f"{tkr}:{ed}"] = "bhavcopy" if use_bc else "panel"
        tr = trade_record(rec, by_trade.get(f"{tkr}:{ed}", []), open_state=st, s=s, as_of=as_of,
                          cost_leg=cost_leg, closes=closes)
        tr["close_source"] = sources[f"{tkr}:{ed}"]
        if use_bc and CR.factor_before(ev, ed)[1]:
            tr["closes_ca_restated"] = [e["ex_date"] for e in CR.factor_before(ev, ed)[1]]
        trades.append(tr)
    return {"schema_version": SCHEMA_VERSION, "as_of": as_of,
            "book": "uncapped signal ledger (the call record)",
            "cost_model": "scripts/run_bhanushali_sixstep.py:_cost_leg (brokerage + STT + ADV-tiered slippage, per leg)",
            "close_source_counts": {k: sum(v == k for v in sources.values()) for k in ("bhavcopy", "panel")},
            "bhavcopy_unavailable": why,
            "trades": sorted(trades, key=lambda t: (t["entry_date"], t["ticker"]))}


RESTATED_FILE = Path(__file__).resolve().parents[1] / "data" / "call_fills_restated.csv"


def load_restated(path: Path = RESTATED_FILE) -> list[dict]:
    import csv
    if not Path(path).exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(ln for ln in f if not ln.startswith("#")))


def replay_restated(P: dict, as_of: str, cost_leg, rows: list[dict] | None = None, **kw) -> list[dict]:
    """Owner 2026-12-14: each `replay` row of data/call_fills_restated.csv, run ALONE through the live engine from the
    entry week the card was filled in. Returns call-tranche trades marked `restated_fill` with the ledger-shaped row the
    call record joins to. Nothing here reaches the signal ledger or a book."""
    import copy
    import run_bhanushali_cron as C
    import run_bhanushali_weekly_rank as R94
    out = []
    for x in (load_restated() if rows is None else rows):
        if x["mode"] != "replay":
            continue
        t, ed = x["id"].split(":")[0], x["entry_date"]
        s = copy.deepcopy(P[t])
        # the entry window that contains the published fill date
        keys = [k for k, v in s["entry_win"].items() if ed in {_d(s["dates"][j]) for j in v[0]}]
        if len(keys) != 1:
            raise ValueError(f"{x['id']}: no single signal week holds {ed}")
        s["entry_win"] = {keys[0]: s["entry_win"][keys[0]]}
        led, elog = [], []
        st = R94.backtest({t: s}, None, ledger=led, start=ed, return_state=True, uncapped=True, a_grade={(t, keys[0])},
                          event_log=elog, log_fills=True, **C.LIVE_DISCIPLINE, **C.LIVE_EXIT, **C.LIVE_STALENESS, **C.LIVE_FILL_GUARD)
        tr = build(led, elog, st["open_positions"], {t: s}, as_of, cost_leg, **kw)["trades"]
        if len(tr) != 1 or tr[0]["entry_date"] != ed or abs(float(tr[0]["entry"]) / float(x["fill_price"]) - 1) > 0.02:
            raise ValueError(f"{x['id']}: the replay does not reproduce the published fill {ed} at {x['fill_price']}")
        if led:
            r = led[0]
            row = {"ticker": t, "signal_date": ed, "status": "EXITED", "entry": round(float(r["entry"]), 2),
                   "close_price": round(float(r["exit_px"]), 2), "close_date": _d(r["exit_date"]),
                   "r_multiple": round(float(r["R"]), 2), "net_pnl": round(float(r["net_pnl"]), 2), "exit_reason": str(r["reason"])}
        else:
            row = {"ticker": t, "signal_date": ed, "status": "ACTIVE", "entry": round(float(tr[0]["entry"]), 2),
                   "current_price": round(float(s["c"][-1]), 2)}
        out.append({**tr[0], "restated_fill": x["id"], "ledger_row": row})
    return out


def write_from_scan(sd: Path, led_all, event_log, open_positions, P, as_of: str) -> dict:
    from run_bhanushali_sixstep import _cost_leg
    rec = build(led_all, event_log, open_positions, P, as_of, lambda adv, n: _cost_leg(adv, n),
                ca_events=CR.load_events(as_of))
    try:
        extra = replay_restated(P, as_of, lambda adv, n: _cost_leg(adv, n), ca_events=CR.load_events(as_of))
    except Exception as exc:  # noqa: BLE001 - keep last week's restated trade rather than lose it or the record
        print(f"::warning::restated-fill replay FAILED ({type(exc).__name__}: {exc}); last scan's values carried", flush=True)
        extra = [t for t in (load(Path(sd) / OUT_FILE) or {}).get("trades") or [] if t.get("restated_fill")]
    rec["trades"] = sorted(rec["trades"] + extra, key=lambda t: (t["entry_date"], t["ticker"]))
    (Path(sd) / OUT_FILE).write_text(json.dumps(rec, indent=1, default=str) + "\n", encoding="utf-8")
    return rec


def load(path: Path) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - before the first scan writes it
        return None


def restate_committed(rec: dict, ca_events: dict) -> int:
    """Put the bhavcopy closes of an already-written record onto the post-event basis, once (a trade carrying
    `closes_ca_restated` for the same ex-dates is left alone). Returns the trades changed. Offline repair of a
    record written before the restatement existed; the cron's build() does the same thing at write time."""
    n = 0
    for t in (rec or {}).get("trades") or []:
        ev = (ca_events or {}).get(t.get("ticker"))
        hit = CR.factor_before(ev, t.get("entry_date") or "")[1]
        if not hit or t.get("close_source") != "bhavcopy":
            continue
        exs = [e["ex_date"] for e in hit]
        if t.get("closes_ca_restated") == exs:
            continue
        t["closes"] = CR.restate_closes(t.get("closes") or [], ev)
        t["closes_ca_restated"] = exs
        n += 1
    return n

