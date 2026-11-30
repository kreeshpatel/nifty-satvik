"""Confirm an announced bonus/split from the exchange and the CA feeds, and show the adjusted position (owner tool).

Owner decision 2026-11-29 (TECHM): once the ex-date has traded, confirm it from
  - the NSE bhavcopy: the ex-date opening gap open(ex) / close(previous session) is consistent with the ratio
    (implied move within the engine's +-20% GAP_TOL);
  - the NSE corporate-actions listing API and the exchange's bc file (ratio and ex-date);
  - the vendor's split feed (informational: yfinance Ticker.splits).
If confirmed, print the adjusted paper-book position (shares / f; entry, stop, target x f; return on the ex-date
close) and the exact approved-restatement line for results/forward_record/amendments.json. With --declare it
appends that line (the owner's approval is this command, run on their instruction); without it, nothing is written.

    python scripts/ca_confirm_event.py --symbol TECHM --ex-date 2026-11-30 --ratio "1:1" --trade-key "TECHM|2026-10-19"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nq.data import bhavcopy as BC  # noqa: E402
from nq.data import ca_engine as E  # noqa: E402

AMEND = ROOT / "results" / "forward_record" / "amendments.json"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--ex-date", required=True)
    ap.add_argument("--ratio", required=True, help='bonus "a:b" or split "FV x->y"')
    ap.add_argument("--trade-key", required=True, help="the history key, e.g. TECHM|2026-10-19")
    ap.add_argument("--portfolio", default=str(ROOT / "results" / "paper_portfolio_weekly.json"))
    ap.add_argument("--declare", action="store_true")
    a = ap.parse_args(argv)
    ex = pd.Timestamp(a.ex_date)
    ann_text = f"Bonus {a.ratio}" if ":" in a.ratio else a.ratio
    f = E.parse_announcement(ann_text)["factor"] or E.parse_announcement(
        "Face Value Split (Sub-Division) - From Rs %s/- Per Share To Rs %s/- Per Share" % tuple(a.ratio.replace("FV", "").split("->")))["factor"]
    BC.backfill(str((ex - pd.Timedelta(days=10)).date()), str((ex + pd.Timedelta(days=3)).date()))
    b = BC.load()
    rows = b[(b["symbol"] == a.symbol) & (b["series"] == "EQ")].sort_values("date")
    on = rows[rows["date"] == ex]
    prev = rows[rows["date"] < ex].tail(1)
    checks = {}
    if on.empty or prev.empty:
        print(f"NOT CONFIRMED: no bhavcopy row for {a.symbol} on {ex.date()} (or before it) yet.")
        return 2
    gap = float(on["open"].iloc[0]) / float(prev["close"].iloc[0])
    checks["exchange_gap"] = {"prev_close": float(prev["close"].iloc[0]), "open": float(on["open"].iloc[0]),
                              "close": float(on["close"].iloc[0]), "gap": round(gap, 4), "factor": f,
                              "implied_move_pct": round(100 * (gap / f - 1), 2), "ok": abs(gap / f - 1) <= E.GAP_TOL}
    rows_api, ok_api, note_api = E.fetch_announcements(ex - pd.Timedelta(days=3), ex + pd.Timedelta(days=3))
    api = [r for r in rows_api if r.get("symbol") == a.symbol and abs(E.parse_announcement(r.get("subject", "")).get("factor") or 0 - 0) > 0]
    checks["nse_listing"] = {"reachable": ok_api, "rows": [(r.get("exDate"), r.get("subject")) for r in api],
                             "ok": any(pd.Timestamp(pd.to_datetime(r["exDate"], dayfirst=True)) == ex
                                       and abs((E.parse_announcement(r["subject"])["factor"] or 0) / f - 1) <= E.F_TOL for r in api)}
    rows_bc, ok_bc, note_bc = E.fetch_bc_file(ex - pd.Timedelta(days=5), ex)
    bc = [r for r in rows_bc if r["symbol"] == a.symbol]
    checks["exchange_bc_file"] = {"reachable": ok_bc, "rows": [(r["exDate"], r["subject"]) for r in bc],
                                  "ok": any(pd.Timestamp(r["exDate"]) == ex and abs((E.parse_announcement(r["subject"])["factor"] or 0) / f - 1) <= E.F_TOL for r in bc)}
    try:
        import yfinance as yf
        sp = yf.Ticker(a.symbol + ".NS").splits
        checks["vendor_split_feed"] = {k.strftime("%Y-%m-%d"): float(v) for k, v in sp.tail(3).items()}
    except Exception as exc:  # noqa: BLE001
        checks["vendor_split_feed"] = f"{type(exc).__name__}: {exc}"
    # Owner 2026-11-29: ALL THREE must pass - the exchange gap, the NSE listing and the exchange CA record (bc file).
    confirmed = checks["exchange_gap"]["ok"] and checks["nse_listing"]["ok"] and checks["exchange_bc_file"]["ok"]
    print(f"CHECKS gap={checks['exchange_gap']['ok']} listing={checks['nse_listing']['ok']} bc_file={checks['exchange_bc_file']['ok']}")
    print(json.dumps(checks, indent=1, default=str))
    if not confirmed:
        print("NOT CONFIRMED: leave the hold in place and report.")
        return 2
    pos = json.loads(Path(a.portfolio).read_text(encoding="utf-8"))["positions"].get(a.symbol)
    if pos:
        p = {"shares": pos["shares"], "entry": pos["entry_price"], "stop": pos["atr_stop"], "target": pos["target"]}
        adj = E.apply_split_or_bonus(p, f)
        close = checks["exchange_gap"]["close"]
        print(json.dumps({"before": p, "after": {k: round(adj[k], 2) for k in ("shares", "entry", "stop", "target")},
                          "return_on_ex_close_pct": round(100 * (close / adj["entry"] - 1), 2),
                          "r_multiple_on_ex_close": round((close - adj["entry"]) / (adj["entry"] - adj["stop"]), 3)}, indent=1))
    line = (f"{ex.date()}: {a.symbol} {ann_text} ex {ex.date()} confirmed from the NSE bhavcopy (opening gap "
            f"{checks['exchange_gap']['gap']} vs factor {f}) and the exchange corporate-action record; the vendor "
            "back-adjusted the history, so the rebuilt entry, stop and target are x factor and the shares / factor. "
            "R and rupee P&L unchanged. Owner-approved 2026-11-29.")
    print(f'AMENDMENT  "{a.trade_key}": "{line}"')
    if a.declare:
        cur = json.loads(AMEND.read_text(encoding="utf-8")) if AMEND.exists() else {}
        if a.trade_key in cur:
            print("already declared; nothing written")
        else:
            cur[a.trade_key] = line
            AMEND.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"declared in {AMEND.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
