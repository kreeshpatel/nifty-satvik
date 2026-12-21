"""The trade-accounting standard (owner 2026-11-29), one test per rule, on fixtures: scripts/call_metrics.py
apply_accounting / accounting_summary / statutory_adjustment."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import call_metrics as CM  # noqa: E402

RATES = CM.load_statutory()
ZERO = {k: 0 for k in ("exchange_txn_pct", "sebi_fee_pct", "ipft_pct", "stamp_duty_buy_pct", "gst_pct", "dp_charge_per_sell_inr")}
TRI = [("2026-11-02", 100.0), ("2026-11-06", 102.0), ("2026-11-13", 104.0)]


def _tr(trade_id="A:2026-11-02", entry=100.0, stop0=95.0, sh0=2000.0, tranches=(), remaining=0.0, last=None, status="CLOSED",
        ledger_net=None, ledger_r=None, entry_cost=0.0):
    return {"trade_id": trade_id, "entry": entry, "stop0": stop0, "sh0": sh0, "tranches": list(tranches),
            "remaining_shares": remaining, "last_close": last, "status": status, "engine_cost_entry": entry_cost,
            "unrealised_gross": remaining * ((last or entry) - entry), "ledger_net_pnl": ledger_net, "ledger_r": ledger_r}


def _row(state="EXITED", **kw):
    r = dict(ticker="A", entry_date="2026-11-02", issued_date="2026-10-30", state=state, fill_price=100.0, stop=95.0,
             stop0=95.0, shares=2000.0, exit_date="2026-11-13" if state == "EXITED" else None, corporate_action_pending=False)
    r.update(kw)
    return r


def _leg(date, price, shares, sh0=2000.0, cost=0.0, en=100.0):
    return {"date": date, "price": price, "shares": shares, "fraction_of_original": shares / sh0,
            "gross": round(shares * (price - en), 2), "engine_cost": cost}


def test_rule1_partial_exits_are_the_sum_of_tranches():
    # 40% at +2R (110), 60% stopped at 95: blended = 0.4*110 + 0.6*95 = 101; P&L = 800*10 + 1200*(-5) = +2,000
    t = _tr(tranches=[_leg("2026-11-06", 110.0, 800), _leg("2026-11-13", 95.0, 1200)], ledger_net=2000.0, ledger_r=0.2)
    rows = [_row(price_return_pct=1.0)]
    CM.apply_accounting(rows, {t["trade_id"]: t}, ZERO, {}, TRI, "2026-11-13")
    r = rows[0]
    assert r["blended_exit"] == 101.0 and r["gross_pnl_inr"] == 2000.0 and r["tranches_n"] == 2
    assert r["r_gross"] == 0.2                    # 0.4*2R + 0.6*(-1R), weighted by share of the original size


def test_rule2_open_is_realised_plus_unrealised_and_unrecorded_partials_are_excluded():
    t = _tr(status="OPEN", tranches=[_leg("2026-11-06", 110.0, 800)], remaining=1200.0, last=104.0)
    rows = [_row("FILLED", last_price=104.0)]
    CM.apply_accounting(rows, {t["trade_id"]: t}, ZERO, {}, TRI, "2026-11-13")
    r = rows[0]
    assert r["realised_net_inr"] == 8000.0 and r["unrealised_gross_inr"] == 4800.0 and r["gross_pnl_inr"] == 12800.0
    assert r["excluded"] is None
    led = [_row("FILLED", last_price=104.0, r_now=0.8, r_partials_unrecorded=True)]
    CM.apply_accounting(led, {}, ZERO, {}, TRI, "2026-11-13")
    assert led[0]["excluded"] == "partial exits unrecorded (open)"
    assert CM.accounting_summary(led)["all"]["n"] == 0


def test_rule3_win_is_the_whole_trade_net_incl_dividends():
    # "partial profit, then stopped": last tranche loses, the trade nets positive -> a win
    t = _tr(tranches=[_leg("2026-11-06", 110.0, 800), _leg("2026-11-13", 96.0, 1200)], ledger_net=3200.0)
    rows = [_row(exit_reason="stop_part")]
    CM.apply_accounting(rows, {t["trade_id"]: t}, ZERO, {}, TRI, "2026-11-13")
    assert rows[0]["win"] is True and rows[0]["net_total_inr"] == 3200.0
    # a small loss turned positive by a dividend is a win too
    t2 = _tr(tranches=[_leg("2026-11-13", 99.9, 2000)])
    rows2 = [_row()]
    CM.apply_accounting(rows2, {t2["trade_id"]: t2}, ZERO, {"A": [("2026-11-05", 1.0)]}, TRI, "2026-11-13")
    assert rows2[0]["gross_pnl_inr"] == -200.0 and rows2[0]["dividends_inr"] == 2000.0 and rows2[0]["win"] is True


def test_rule4_r_denominator_is_the_initial_stop_on_original_shares_and_ca_rescaling_keeps_r():
    t = _tr(tranches=[_leg("2026-11-13", 90.0, 2000)])
    rows = [_row(stop=99.0)]                       # a trailed/current stop must not be the denominator
    CM.apply_accounting(rows, {t["trade_id"]: t}, ZERO, {}, TRI, "2026-11-13")
    assert rows[0]["risk0_inr"] == 10000.0 and rows[0]["r_gross"] == -2.0
    # a 1:1 bonus: entry, stop and exit halve, shares double -> same rupees, same R
    tb = _tr(entry=50.0, stop0=47.5, sh0=4000.0, tranches=[_leg("2026-11-13", 45.0, 4000, sh0=4000.0, en=50.0)])
    rb = [_row(fill_price=50.0, stop0=47.5, shares=4000.0)]
    CM.apply_accounting(rb, {tb["trade_id"]: tb}, ZERO, {}, TRI, "2026-11-13")
    assert rb[0]["risk0_inr"] == 10000.0 and rb[0]["r_gross"] == -2.0 and rb[0]["gross_pnl_inr"] == -20000.0


def test_rule5_gross_engine_net_statutory_and_full_net():
    t = _tr(tranches=[_leg("2026-11-13", 110.0, 2000, cost=500.0)], entry_cost=400.0)
    rows = [_row()]
    CM.apply_accounting(rows, {t["trade_id"]: t}, RATES, {}, TRI, "2026-11-13")
    r = rows[0]
    stat = CM.statutory_adjustment(200000.0, [220000.0], RATES)
    assert r["gross_pnl_inr"] == 20000.0 and r["engine_cost_inr"] == 900.0 and r["engine_net_inr"] == 19100.0
    assert r["statutory_inr"] == stat and r["net_inr"] == round(19100.0 - stat, 2)
    # the statutory pieces: stamp on the buy only, DP per sell, GST on brokerage + exchange + SEBI + IPFT
    turn = 420000.0
    exch, sebi, ipft, brok = turn * 0.0000307, turn * 0.000001, turn * 0.000001, turn * 0.0003
    expect = exch + sebi + ipft + 0.18 * (brok + exch + sebi + ipft) + 200000.0 * 0.00015 + 15.34
    assert abs(stat - expect) < 0.02


def test_rule6_dividends_on_the_shares_held_at_the_ex_date():
    # 800 sold on 11-06; a Rs 2 dividend ex 11-10 is paid on the remaining 1,200 only
    t = _tr(tranches=[_leg("2026-11-06", 110.0, 800), _leg("2026-11-13", 100.0, 1200)])
    rows = [_row()]
    CM.apply_accounting(rows, {t["trade_id"]: t}, ZERO, {"A": [("2026-11-10", 2.0), ("2026-10-01", 9.0)]}, TRI, "2026-11-13")
    assert rows[0]["dividends_inr"] == 2400.0


def test_rule7_equal_and_capital_weighted_are_both_reported():
    rows = [dict(state="EXITED", net_inr=1, net_total_inr=10000.0, capital_inr=100000.0, r_net=1.0, r_gross=1.0, win=True,
                 gross_pnl_inr=0, engine_net_inr=0, statutory_inr=0, dividends_inr=0),
            dict(state="EXITED", net_inr=1, net_total_inr=-10000.0, capital_inr=400000.0, r_net=-1.0, r_gross=-1.0, win=False,
                 gross_pnl_inr=0, engine_net_inr=0, statutory_inr=0, dividends_inr=0)]
    b = CM.accounting_summary(rows)["closed"]
    assert b["equal_weighted_return_pct"] == 3.75          # mean(+10%, -2.5%)
    assert b["capital_weighted_return_pct"] == 0.0          # 0 / Rs 5L
    assert b["expectancy_r_net"] == 0.0


def test_rule8_excess_is_tranche_weighted_and_na_after_the_tri():
    # 40% exits 11-06 (TRI +2%), 60% exits 11-13 (TRI +4%) -> benchmark 0.4*2 + 0.6*4 = 3.2%
    t = _tr(tranches=[_leg("2026-11-06", 110.0, 800), _leg("2026-11-13", 95.0, 1200)])
    rows = [_row(price_return_pct=1.0)]
    CM.apply_accounting(rows, {t["trade_id"]: t}, ZERO, {}, TRI, "2026-11-13")
    assert rows[0]["bench_return_pct"] == 3.2 and rows[0]["excess_return_pct"] == -2.2
    late = _tr(tranches=[_leg("2026-11-20", 100.0, 2000)])
    r2 = [_row(exit_date="2026-11-20", price_return_pct=0.0)]
    CM.apply_accounting(r2, {late["trade_id"]: late}, ZERO, {}, TRI, "2026-11-20")
    assert r2[0]["bench_return_pct"] is None and r2[0]["excess_return_pct"] is None


def test_rule10_mismatches_are_listed_not_hidden():
    t = _tr(tranches=[_leg("2026-11-13", 90.0, 2000)], ledger_net=-19000.0, ledger_r=-1.5)
    rows = [_row()]
    out = CM.apply_accounting(rows, {t["trade_id"]: t}, ZERO, {}, TRI, "2026-11-13")
    assert rows[0]["rule10"]["ok"] is False
    assert out["rule10_mismatches"][0]["trade_id"] == "A:2026-11-02"


def test_committed_record_headline_matches_its_rows():
    import json
    rec = json.loads((FROZEN / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    assert rec["accounting_summary"] == CM.accounting_summary(rec["rows"])


def test_dividend_feed_parses_appends_and_never_rewrites(tmp_path):
    import dividends_feed as DF
    f = tmp_path / "d.csv"
    f.write_text("# header\nsymbol,ex_date,amount,subject,record_date,source\nA,2026-07-03,5.0,x,03-Jul-2026,manual\n", encoding="utf-8")
    listing = [{"symbol": "A", "series": "EQ", "subject": "Dividend - Rs 5 Per Share", "exDate": "03-Jul-2026"},
               {"symbol": "A", "series": "EQ", "subject": "Final Dividend - Rs 5 Per Share / Special Dividend - Rs 2",
                "exDate": "14-Nov-2026", "recDate": "14-Nov-2026"},
               {"symbol": "B", "series": "EQ", "subject": "Bonus 1:1", "exDate": "30-Nov-2026"},
               {"symbol": "Z", "series": "EQ", "subject": "Dividend - Rs 9", "exDate": "14-Nov-2026"}]
    before = f.read_text(encoding="utf-8")
    res = DF.refresh({"A", "B"}, "2026-06-25", "2026-11-27", path=f, listing_fn=lambda a, b: listing, retrieved="2026-11-28")
    after = f.read_text(encoding="utf-8")
    assert res == {"appended": 1, "unavailable": None} and after.startswith(before)
    assert "A,2026-11-14,7.0," in after and "B," not in after and "Z," not in after
    assert DF.refresh({"A"}, "a", "b", path=f, listing_fn=lambda a, b: None)["unavailable"]
    assert f.read_text(encoding="utf-8") == after


def test_daily_curve_marks_each_session_from_the_tranches():
    t = _tr(tranches=[_leg("2026-11-04", 110.0, 800)], remaining=1200.0, last=104.0, status="OPEN")
    t["closes"] = [["2026-11-02", 100.0], ["2026-11-03", 102.0], ["2026-11-04", 108.0], ["2026-11-05", 104.0]]
    rows = [_row("FILLED", last_price=104.0)]
    CM.apply_accounting(rows, {t["trade_id"]: t}, ZERO, {}, TRI, "2026-11-05")
    c = CM.daily_curve(rows, {t["trade_id"]: t}, "2026-11-05", TRI, [])
    v = {p["date"]: p["value"] for p in c["record"]}
    assert c["daily"] and v["2026-11-02"] == 100.0
    assert v["2026-11-03"] == round((1e6 + 2000 * 2) / 1e4, 3)                 # 2,000 sh x +2
    assert v["2026-11-05"] == round((1e6 + 800 * 10 + 1200 * 4) / 1e4, 3)      # tranche booked + remainder marked
    assert CM.daily_curve(rows, {}, "2026-11-05", TRI, []) is None
