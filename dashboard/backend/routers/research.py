"""Research page: the Rs 10L paper book's record and the 60/40 forward benchmark beside it.

GET /api/research/book-10l

The Rs 10L paper book is the owner's capped simulation (ADR 0011, docs/DATA_MAP.md §1), so this payload is
admin-only. It becomes visible to members only when BOTH hold:
  - the config flag BOOK_10L_PUBLIC is on (env, default off), and
  - results/paper_trades_10l.jsonl holds at least BOOK_10L_PUBLIC_MIN_RECORDED closed trades whose
    provenance is "recorded" (written by the scan), not "inferred" (back-filled from archives).

Every number here is read from committed artifacts; nothing is re-simulated:
  results/paper_trades_10l.jsonl          closed trades (append-only; restatement lines supersede by trade_id)
  results/paper_portfolio_weekly.json     open positions and book value
  results/portfolio_history_weekly.csv    book NAV by date
  forward/benchmark_60_40/ledger.jsonl    the 60/40 forward benchmark, one line per Friday
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter, Depends

from auth import get_current_user
import config
from database import User
from github_data import fetch_github_csv, fetch_github_json, fetch_github_jsonl

# the same risk statistics the issued-calls record uses (scripts/call_metrics.py), so the two panels agree
_SCRIPTS = str(Path(__file__).resolve().parents[3] / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
import call_metrics as CM  # noqa: E402
import paper_trades_10l as PT  # noqa: E402

router = APIRouter(tags=["research"])

TRADES = "results/paper_trades_10l.jsonl"
NOTES = "results/lifecycle_notes.jsonl"            # append-only lifecycle notes (pipelines/lifecycle/notes.py)
BOOK = "results/paper_portfolio_weekly.json"
NAV = "results/portfolio_history_weekly.csv"
BENCH = "forward/benchmark_60_40/ledger.jsonl"
# Owner-only display: why each live stop happened (diagnostics/research/2026-12_stop_forensics.md). It is shown to the
# admin only, even when the book itself is public, and it feeds nothing.
STOP_CAUSES = "diagnostics/research/2026-12_stop_forensics/stop_causes_live.json"


def current_trades(lines: list[dict] | None) -> list[dict]:
    """The writer's own reading (scripts/paper_trades_10l.py): first trade line per trade_id with every later
    restatement's `new` values applied; annotation lines never change a trade."""
    return list(PT.current_from_lines([ln for ln in lines or [] if isinstance(ln, dict) and ln.get("trade_id")]).values())


def excluding_annotated(book: dict | None, annotations: list[dict], start_value: float) -> dict | None:
    """The book's return with each annotated OPEN position's unrealised P&L taken out (as if never bought:
    its cost stays cash). A separate, labelled line beside the record — it never replaces it."""
    pos = (book or {}).get("positions") or {}
    hit = [a for a in annotations if a.get("ticker") in pos and str(pos[a["ticker"]].get("entry_date"))[:10] == a.get("entry_date")]
    if not hit or not (book or {}).get("total_value"):
        return None
    pnl = sum(float(pos[a["ticker"]].get("unrealised_pnl") or 0.0) for a in hit)
    tv = float(book["total_value"])
    return {"tickers": [a["ticker"] for a in hit], "removed_pnl": round(pnl, 2),
            "value": round(tv - pnl, 2), "return_pct": round((tv - pnl) / start_value * 100.0 - 100.0, 2),
            "record_return_pct": round(tv / start_value * 100.0 - 100.0, 2),
            "basis": "annotated open positions' unrealised P&L removed; entry costs not modelled"}


def book_summary(trades: list[dict], book: dict | None) -> dict:
    """Closed-trade stats over trades with a known exit; trades with an unknown exit are counted, never guessed."""
    known = [t for t in trades if t.get("exit_price") is not None and t.get("entry")]
    rets = [(float(t["exit_price"]) / float(t["entry"]) - 1.0) * 100.0 for t in known]
    positions = (book or {}).get("positions") or {}
    return {
        "closed": len(trades),
        "closed_exit_known": len(known),
        "closed_exit_unknown": len(trades) - len(known),
        "recorded": sum(t.get("provenance") == "recorded" for t in trades),
        "inferred": sum(t.get("provenance") == "inferred" for t in trades),
        "avg_return_pct": round(sum(rets) / len(rets), 2) if rets else None,
        "win_rate_pct": round(sum(r > 0 for r in rets) / len(rets) * 100.0, 1) if rets else None,
        "wins": sum(r > 0 for r in rets),
        "open": len(positions) if isinstance(positions, dict) else 0,
        "position_cap_pct": 20,
        "book_value": (book or {}).get("total_value"),
        # risk-aware: expectancy in R over closed trades with a known exit (the ₹10L book's own r_multiple)
        "risk": {
            **CM.r_stats([t.get("r_multiple") for t in known if t.get("r_multiple") is not None]),
            "pnl_inr": round(sum(float(t["shares"]) * (float(t["exit_price"]) - float(t["entry"]))
                                 for t in known if t.get("shares")), 0) if any(t.get("shares") for t in known) else None,
            "deployed_inr": round(sum(float(t["shares"]) * float(t["entry"]) for t in known if t.get("shares")), 0),
            "n_closed": len(known), "ready_closed": CM.READY_CLOSED, "too_early": len(known) < CM.READY_CLOSED,
            "pnl_basis": "shares x (exit - entry), before costs",
        },
    }


def benchmark_rows(bench: list[dict] | None, nav_rows: list[tuple[str, float]]) -> dict:
    """The 60/40 ledger and the book, both indexed to 100 on the benchmark's first Friday (the shared start)."""
    bench = sorted([b for b in bench or [] if isinstance(b, dict) and b.get("friday")], key=lambda b: b["friday"])
    if not bench:
        return {"start_date": None, "rows": []}
    start = bench[0]["friday"]
    nav = dict(nav_rows)

    def book_on(day: str):
        # the book's NAV on that date, else its last value before it (a Friday holiday)
        prior = [d for d in nav if d <= day]
        return nav[max(prior)] if prior else None

    b0, pre0, post0 = book_on(start), bench[0].get("pre_tax_nav"), bench[0].get("after_tax_nav")
    idx = lambda v, base: round(float(v) / float(base) * 100.0, 2) if v is not None and base else None
    rows = []
    for b in bench:
        bv = book_on(b["friday"])
        rows.append({
            "week": b.get("week"), "friday": b["friday"], "status": b.get("status"),
            "pre_tax_nav": b.get("pre_tax_nav"), "after_tax_nav": b.get("after_tax_nav"),
            "pre_tax_index": idx(b.get("pre_tax_nav"), pre0), "after_tax_index": idx(b.get("after_tax_nav"), post0),
            "book_nav": bv, "book_index": idx(bv, b0),
        })
    return {"start_date": start, "rows": rows}


TAX_CFG = Path(__file__).resolve().parents[3] / "config" / "tax_india_fy2627.yaml"


def tax_rates(path: Path = TAX_CFG) -> dict:
    """stcg / ltcg / cess / ltcg_exemption from the repo's tax config (the same file the tax-lot simulator,
    forward/benchmark_60_40/taxlots.py, reads). Parsed by key: pyyaml is not a backend dependency."""
    import re
    out = {}
    try:
        txt = Path(path).read_text(encoding="utf-8")
        for k in ("stcg", "ltcg", "cess", "ltcg_exemption"):
            m = re.search(rf"^\s*{k}:\s*([0-9.]+)", txt, re.M)
            if m:
                out[k] = float(m.group(1))
    except Exception:  # noqa: BLE001
        pass
    return out


def fy_of(day: str) -> str:
    y, m = int(day[:4]), int(day[5:7])
    a = y if m >= 4 else y - 1
    return f"FY{a}-{str(a + 1)[2:]}"


def realised_tax(trades: list[dict], today: str, rates: dict) -> dict:
    """The Rs 10L paper book's realised gains and losses in the current financial year (Apr-Mar), split short-term
    (held <= 12 months) and long-term, and the tax value of the losses at the config's rates incl. cess.
    Gains are shares x (exit - entry), before costs. Trades whose exit is unknown are counted, not guessed.
    CONFIRM WITH CA: rates, the 12-month rule's day count, and set-off order (STCL vs STCG then LTCG; LTCL vs LTCG)."""
    import pandas as pd
    fy = fy_of(today)
    st_g = st_l = lt_g = lt_l = 0.0
    unknown = []
    for t in trades:
        if t.get("exit_price") is None or not t.get("exit_date"):
            unknown.append(t.get("trade_id"))
            continue
        if fy_of(str(t["exit_date"])[:10]) != fy or not t.get("shares"):
            continue
        g = float(t["shares"]) * (float(t["exit_price"]) - float(t["entry"]))
        ed = t.get("entry_date") or str(t.get("trade_id", "")).split(":")[-1]
        try:
            held = (pd.Timestamp(t["exit_date"]) - pd.Timestamp(ed)).days
        except Exception:  # noqa: BLE001 - no entry date: count it short-term (the conservative side)
            held = 0
        lt = held > 365
        if lt:
            lt_g, lt_l = (lt_g + g, lt_l) if g > 0 else (lt_g, lt_l - g)
        else:
            st_g, st_l = (st_g + g, st_l) if g > 0 else (st_g, st_l - g)
    cess = 1.0 + rates.get("cess", 0.0)
    stcg, ltcg = rates.get("stcg"), rates.get("ltcg")
    # set-off within the year: LTCL only against LTCG; STCL against STCG, then LTCG
    lt_used = min(lt_l, lt_g)
    st_vs_st = min(st_l, st_g)
    st_vs_lt = min(st_l - st_vs_st, lt_g - lt_used)
    value_used = (st_vs_st * (stcg or 0) + (lt_used + st_vs_lt) * (ltcg or 0)) * cess
    carry_st, carry_lt = st_l - st_vs_st - st_vs_lt, lt_l - lt_used
    return {"fy": fy, "stcg": round(st_g, 0), "stcl": round(st_l, 0), "ltcg": round(lt_g, 0), "ltcl": round(lt_l, 0),
            "stcl_available": round(carry_st, 0), "ltcl_available": round(carry_lt, 0),
            "tax_saved_this_fy": round(value_used, 0),
            "tax_value_if_offset": round((carry_st * (stcg or 0) + carry_lt * (ltcg or 0)) * cess, 0),
            "rates": {"stcg": stcg, "ltcg": ltcg, "cess": rates.get("cess")}, "exit_unknown": unknown,
            "source": "config/tax_india_fy2627.yaml (rates); results/paper_trades_10l.jsonl (trades)",
            "caveat": "CONFIRM WITH CA. Before costs; paper trades, not a tax filing."}


def _nav_rows() -> list[tuple[str, float]]:
    df = fetch_github_csv(NAV)
    if df is None or df.empty or "date" not in df or "total_value" not in df:
        return []
    return [(str(d)[:10], float(v)) for d, v in zip(df["date"], df["total_value"]) if v == v]


def is_public(trades: list[dict]) -> bool:
    recorded = sum(1 for t in trades if t.get("provenance") == "recorded" and t.get("exit_date"))
    return bool(getattr(config, "BOOK_10L_PUBLIC", False)) and recorded >= int(getattr(config, "BOOK_10L_PUBLIC_MIN_RECORDED", 10))


@router.get("/research/book-10l")
def get_book_10l(user: User = Depends(get_current_user)):
    lines = fetch_github_jsonl(TRADES) or []
    trades = current_trades(lines)
    if not (user.is_admin or is_public(trades)):
        return {"visible": False}
    book = fetch_github_json(BOOK)
    notes = PT.annotations_from_lines(lines)
    return {
        "visible": True,
        "public": is_public(trades),
        "summary": book_summary(trades, book if isinstance(book, dict) else None),
        "benchmark": benchmark_rows(fetch_github_jsonl(BENCH), _nav_rows()),
        "annotations": notes,
        # the ₹10L book is the live_swing lifecycle record: its notes, incl. the corrected-NAV trigger (owner page)
        "lifecycle_notes": [n for n in (fetch_github_jsonl(NOTES) or []) if isinstance(n, dict) and n.get("strategy") == "live_swing"],
        "tax_fy": realised_tax(trades, __import__("datetime").date.today().isoformat(), tax_rates()),
        "excluding_annotated": excluding_annotated(book if isinstance(book, dict) else None, notes,
                                                   float(getattr(config, "INITIAL_CAPITAL", 1_000_000.0))),
        "stop_causes": (fetch_github_json(STOP_CAUSES) if user.is_admin else None),
        "sources": {"trades": TRADES, "book": BOOK, "nav": NAV, "benchmark": BENCH},
    }
