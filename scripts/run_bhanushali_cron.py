"""Live / paper runner for the weekly-swing book (FORWARD-WATCH).

Self-sufficient: refreshes the live OHLCV cache itself, then re-runs the tested engine from a fixed
inception, and serializes the CURRENT state to the dashboard envelope (results/*_weekly.json/.csv).
Live == engine by construction: the same deterministic, PIT-clean code that produced the research
run generates the live signals — no re-implementation.

WHAT ACTUALLY RUNS (corrected 2026-07-29 — the docstring previously described the superseded 0091
engine and a time cap that no longer exists; constitution bug B-2):
  * signals + book : run_bhanushali_weekly_rank (R94) — prep_weekly_rank + backtest, i.e. the 0093
                     + Nifty-50 signal set with CRS-ranked fills (finding 0038), NOT
                     run_bhanushali_weekly_sma / weekly_full (finding 0034).
  * overlays ON    : LIVE_DISCIPLINE (docs/decisions/0009) + LIVE_EXIT = config P
                     (docs/decisions/0010) + LIVE_STALENESS (constitution B-1 fix).
  * TIME CAP       : NONE. Config P's weekly branch decides stop / blow-off pattern / 44w-SMA
                     runner break and returns before any cap check, so neither the 13-week cap nor
                     the 52-week backstop that the P2 exit carried is reachable. A position runs
                     until a tranche, the stop, the SMA break, or the B-1 staleness guard closes
                     it. HOLD_DAYS_DISPLAY below is a CARD HINT ONLY and does not bound anything.
                     Whether the book SHOULD run uncapped is an open owner decision recorded for
                     the Oct-1 review (diagnostics/research/oct1_binder_decisions.md).
  * headline numbers from the frozen research run do NOT describe this configuration — see
    constitution divergence D3.

CADENCE — a weekly-swing book only changes after Friday's weekly close, so this runs on its OWN schedule:
**every Saturday 6 PM IST** (.github/workflows/cron-bhanushali-scanner.yml). Saturday's download picks up the
just-closed Friday bar; the signals it computes are actionable the following Mon/Tue (buy in the band).
Idempotent — recomputed from inception each run (see the known mutable-record caveat, finding-0035 TODO).

MODELED FILLS — the book models entries at the in-range open; live you place a limit order inside the
band. Forward-watch record, NOT a live broker ledger. Clean forward inception (owner choice): default
--start = go-live date, so the book only reflects trades from inception forward; empty until fresh
post-inception bars exist (valid, not an error).

    python scripts/run_bhanushali_cron.py --start 2026-07-04            # cron (downloads)
    python scripts/run_bhanushali_cron.py --start 2025-01-01 --no-download  # local/offline test
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from config import NSE_HOLIDAYS, RESULTS_DIR  # noqa: E402
from nq.data.membership import load_membership  # noqa: E402
from nq.data.ohlcv import OHLCV_CACHE, load_ohlcv_cache  # noqa: E402
from nq.engine.portfolio import STALE_ABSENT_DAYS  # noqa: E402  — B-1 guard (shared with momentum)
import run_bhanushali_weekly_crs as CRS  # noqa: E402  (Nifty-50 CSV path + index plumbing)
import run_bhanushali_weekly_rank as R94  # noqa: E402  — LIVE strategy: 0093-N50 + ranked fill (finding 0038)

INCEPTION_DEFAULT = "2026-07-04"
TARGET_R = 2                     # config P books its first tranche at +2R -> the displayed target
# DEGENERATE-STOP GUARD (owner amendment 2026-11-17). A signal whose initial stop sits inside this fraction of
# the entry is a DATA ERROR, not a trade, and is refused. Not a fitted parameter: the only occurrence in 5.5
# years sits at 0.0074% and the next-smallest stop distance is 1.161%, so any value from ~0.01% to ~1.1%
# behaves identically. 0.005 matches the research-side filter so there is one number, not two.
MIN_STOP_DISTANCE = 0.005
HOLD_DAYS_DISPLAY = 65          # CARD HINT ONLY — it bounds NOTHING. Under the live config-P exit there is
                                # no time cap and no 52-week backstop (the P2 exit's backstop went away with
                                # the P swap; constitution B-2/G6), so realised holds are unbounded above.
# LIVE EXIT (2026-07-15 owner decision — Phase-2 exit; see docs/decisions ADR + config_CHANGELOG). Replaces the
# 13-week time cap with a no-cap hold + a blow-off-bar exit @2.5R (+ a 20-week-close backstop). Owner-override of
# the forward-wall route (ships a portfolio Sharpe/CAGR give for -8pp drawdown + fewer/higher-return trades). The
# backtest() DEFAULTS are left OFF so the frozen 0094 research run stays byte-identical (1.132/255).
P2_EXIT = dict(no_time_cap=True, wk20_trail_pct=0.04, blowoff_arm_r=2.5)
# LIVE DISCIPLINE (2026-07-16 owner decision — see docs/decisions/0009 + config_CHANGELOG +
# research/substrate/FINDING_owner_discipline.md). Owner-OVERRIDE on RISK APPETITE, not an edge claim:
# the owner pre-accepted a return cost ("i dont care even if it gave good returns, then our book is badly
# traded ... max 20 percent is fine, if more than 10 percent then our R is distorted").
#   ext_cap 0.20         skip any fill priced >20% above the signal-week 44w SMA (pure SELECTION; the
#                        stop is untouched — this is the rule-faithful half).
#   max_risk_pct 0.10    stop = max(signal-week low, entry x 0.90). NOTE this LIFTS the stop off the
#                        candle low when the low is further, which DEVIATES from the taught rule by
#                        explicit owner instruction.
#   max_notional_pct 0.20  no name exceeds 20% of sizing equity. A GUARDRAIL against runaway single-name
#                        risk — NOT a performance lever: FINDING_more_slots showed concentration is
#                        load-bearing (4-5 names 1.21 > 7 names 0.97 > 10 names 0.81 on the 22-26 slice).
# Measured on the A-ONLY book that actually trades (parity-checked against the recorded 1.004/171):
#   Sharpe 1.004->1.055, CAGR 20.9->20.2%, MaxDD -36.4->-31.2% (+5.2pp),
#   median STOP WIDTH 13.7->9.1% of entry, mean hold 19.1->12.4wk, win 54->51%,
#   2022-26 slice 1.17->1.04 (the one negative).
#   ("median R" in older notes meant this stop width, NOT an R-multiple — DEFINITIONS_REGISTER §2.)
# Return-neutral, NOT certified: no DSR gate passes a +0.05 in-sample delta at cumulative trial 122.
# backtest() DEFAULTS stay OFF so the frozen 0094 research run is byte-identical (1.132/255).
LIVE_DISCIPLINE = dict(ext_cap=0.20, max_risk_pct=0.10, max_notional_pct=0.20)
# NO FILL AT OR BELOW THE STOP (prod-fix, owner 2026-12-03; diagnostics/research/2026-12_fill_vs_stop.md). The
# engine fills on any open strictly inside (band low, band high), but the card's stop is max(band low, entry x 0.90),
# so the band low can sit under the printed stop (J&K Bank: 145.25 < 149.75). An open between them buys a position
# that starts already stopped out. Every book the cron builds refuses such an open ("Not filled: open at or below
# stop"); the order stays live for the rest of the window. Impact at adoption: the live record has 0 such fills of 39
# (unchanged); the live-config uncapped backtest 2017-24 has 4 of 655. backtest() DEFAULT stays OFF, so the frozen
# 0094 run and the lab are byte-identical.
LIVE_FILL_GUARD = dict(no_fill_at_or_below_stop=True)
# LIVE STALENESS GUARD (constitution bug B-1, fixed 2026-07-29). Before this, a held name that
# stopped printing bars (suspension / delisting-in-progress) was skipped by the exit loop FOREVER
# and carried in NAV at its ENTRY price — an unmanageable position and a silently flattered NAV
# that the Oct-1 scorecard's Sharpe/MaxDD gates read. The threshold is the momentum engine's
# STALE_ABSENT_DAYS (10 sessions), not a new invented parameter, so the two books age an absent
# holding identically. Impact on the live record at adoption: NONE — the pre-fix census
# (diagnostics/research/b1_absent_bar_census.md) found zero absent-bar holdings ever, so this
# lands with a provably zero diff on the book to date. backtest() DEFAULTS stay OFF so the frozen
# 0094 research run is byte-identical (golden cell `frozen_defaults`).
LIVE_STALENESS = dict(stale_absent_days=STALE_ABSENT_DAYS)
# LIVE CORPORATE ACTIONS — B′ (2026-09-15 owner decision, standing rule; see the dated block
# `live_corporate_actions_change` in models/bhanushali_weekly/config.json). The engine prices held
# positions on RAW closes, so a demerger reads as a crash through the stop: HEG (ex 2026-09-07,
# 728.25 -> 272.20) queued a full stop exit at −6.55R for value that had in fact been handed to the
# holder as new shares. For every registered demerger on a position held INTO the ex-date, the book
# now realises the spun-off slice at the prior close and carries the remaining shares re-based
# (R94._apply_demerger). The events come from the post-harvest addendum — the file new events are
# registered in — and only rows the cleaner deliberately LEFT as a cliff: a series the vendor already
# back-adjusted has nothing to re-base (and the engine also checks the prices themselves).
# LIVE PREP — COMPLETED WEEKS ONLY (prod-fix 2026-09-15; see R94.week_closed_at). Before this, a run
# made on any day but Friday/Saturday used that day's close as the weekly close, and every weekly exit
# fired on it: the 2026-09-15 (Tuesday) manual scan published six false "SELL at Monday's open" stop
# exits. The last bar of a still-open week now decides nothing, and a week that ends early because the
# rest of it is NSE holidays still counts as closed. prep_weekly_rank's default stays OFF so the frozen
# research run and the golden master are byte-identical.
LIVE_PREP = dict(complete_weeks_only=True)
# NO RETROACTIVE ENTRANTS (2026-10-19, prod-fix to ADR-0017). The weekly history is rebuilt from
# inception every scan, and Grade A is the top-5-by-CRS of EVERY signal in a setup week. When the live
# universe gained 48 names (2026-10-16 scan), their PAST signals entered past weeks' rankings: ZYDUSWELL
# displaced HINDZINC (a closed -1.65R trade) in the week of 2026-08-31 and ABDL displaced the open
# BANDHANBNK in the week of 2026-09-14 - the forward record rewritten by a universe change. A name
# outside the carried snapshot may therefore signal only from the later of the day it entered the live
# scan and the start of its current index membership.
LIVE_UNIVERSE_EFFECTIVE = "2026-10-16"
CORPORATE_ACTIONS_ADDENDUM = ROOT / "data" / "corporate_actions_post_harvest.csv"
# LIVE CORPORATE-ACTION HOLD (2026-09-16 owner decision; see R94.CA_HOLD_DROP and the dated block
# `live_corporate_action_hold` in models/bhanushali_weekly/config.json). B′ only credits a demerger that
# is registered; an unregistered one would still be stopped out on the re-based price. A held name that
# opens or closes >= 15% below the prior close with nothing registered is frozen and its card asks for a
# review. Released by registering the event, or by a GENUINE_MOVE row in the reviews file.
CORPORATE_ACTION_REVIEWS = ROOT / "data" / "corporate_action_reviews.csv"
# INTERIM HOLD CAP (owner 2026-12-08, Part A1; dated block `live_ca_hold_weekly_cap` in config.json): a hold still
# unresolved at the next weekly close exits there as 'ca_pending_confirmation'; the EOD scan raises RED.
LIVE_CA_HOLD = dict(ca_hold_drop=R94.CA_HOLD_DROP, ca_hold_weekly_exit=True)
_CA_REVIEW_VERDICTS = {"GENUINE_MOVE"}


def load_ca_reviews(path: Path = CORPORATE_ACTION_REVIEWS) -> frozenset:
    """{(symbol, 'YYYY-MM-DD')} the owner has reviewed as NOT a corporate action. Missing file => none."""
    if not Path(path).exists():
        return frozenset()
    df = pd.read_csv(path, comment="#", dtype=str)
    out = set()
    for _, r in df.iterrows():
        verdict = str(r["verdict"]).strip()
        if verdict not in _CA_REVIEW_VERDICTS:
            raise ValueError(f"{Path(path).name}: {r['symbol']} {r['date']} has verdict {verdict!r}; the only "
                             f"release here is {sorted(_CA_REVIEW_VERDICTS)} — a real corporate action is "
                             f"registered in {CORPORATE_ACTIONS_ADDENDUM.name} instead")
        out.add((str(r["symbol"]).strip(), str(pd.Timestamp(str(r["date"]).strip()).date())))
    return frozenset(out)
_CA_CLIFF_RESOLUTION = "LEFT_UNADJUSTED_AS_INTENDED"


def genuine_move_releases(ohlcv: dict, start: str, results_dir: Path) -> frozenset:
    """Corporate-action holds released automatically as GENUINE_MOVE (owner decision 2026-11-29, see
    `live_ca_genuine_move_release` in models/bhanushali_weekly/config.json and nq/data/genuine_move.py).

    Live only when config/ca_engine.json says genuine_move_release = "live". It adds (symbol, date) pairs to the
    engine's reviewed set exactly as an owner GENUINE_MOVE row in data/corporate_action_reviews.csv would. Fail-safe:
    any missing source or error releases nothing, so the hold and the owner review stay as before."""
    from nq.data import genuine_move as GM
    if GM.release_mode() != "live":
        return frozenset()
    ends = [pd.DatetimeIndex(df.index).max() for df in ohlcv.values() if df is not None and len(df)]
    as_of = str(max(ends).date()) if ends else str(pd.Timestamp.today().date())
    return frozenset(GM.live_releases(ohlcv, start, as_of, results_dir))


def load_demerger_rows(path: Path = CORPORATE_ACTIONS_ADDENDUM) -> list[tuple[str, str, float]]:
    """(ticker, ex_date, retained) for every registered demerger left as a price cliff.

    retained = 1 + series_return: the fraction of the pre-ex value the listed share kept, as MEASURED
    across the ex-date (never assumed). A missing file is an empty register, not an error — the book
    then runs exactly as it did before B′ existed.
    """
    if not Path(path).exists():
        return []
    df = pd.read_csv(path, comment="#")
    rows = []
    for _, r in df.iterrows():
        if str(r["kind"]).strip().lower() != "demerger" or str(r["resolution"]).strip() != _CA_CLIFF_RESOLUTION:
            continue
        retained = 1.0 + float(r["series_return"])
        if not 0.0 < retained < 1.0:
            raise ValueError(f"{r['symbol']} {r['ex_date']}: series_return {r['series_return']} does not describe "
                             f"a demerger (retained {retained:.4f} outside (0, 1)) — fix the register row")
        rows.append((str(r["symbol"]).strip(), str(r["ex_date"]).strip(), retained))
    return rows
# LIVE EXIT = config P (2026-07-16 owner decision — see docs/decisions/0010 + config_CHANGELOG +
# research/substrate/FINDING_pattern_exit.md). A THREE-TRANCHE scaled exit that REPLACES the P2 trend exit:
#   40% booked at +2R (resting limit, intraweek)
#   40% booked on the BLOW-OFF exhaustion pattern (a new-high week closing in its lower third, armed at
#       +2.5R MFE — the one validated 'pattern' exit; the zoo entry detectors are IC~0, finding 0079)
#   20% runner held until a weekly close below the 44-week SMA
# Owner-OVERRIDE (like the P2 exit + discipline adoptions): P maximises the fat tail (in-sample CAGR 27.2%,
# maxR 40.8R) but FAILS the 2022-26 gate (0.91) and runs a -39.5% DD; adopted on owner call, sole
# capital-at-risk. backtest() DEFAULTS stay OFF so the frozen 0094 research run is byte-identical (1.132/255).
P_EXIT = dict(scaled_exit=dict(tp1_r=2.0, tp1_frac=0.40, tp2_r=3.0, tp2_frac=0.0,
                               pattern_frac=0.40, pattern_arm_r=2.5, runner_sma_buffer=0.0))

# ── THE LIVE EXIT — the single swap point (Stage-1 config-swappable interface) ──────────────
# Build the product against THIS object + the card schema in `_exit_plan` below, NOT against
# config P's specific numbers. To change the live book's exit, change ONLY `LIVE_EXIT`: the two
# backtest() calls and the card `exit_plan` both read it, so nothing downstream hard-codes P.
# Currently config P (docs/decisions/0010). To revert to the P2 trend exit: `LIVE_EXIT = P2_EXIT`
# (which has no `scaled_exit` key, so `_exit_plan` falls to its non-scaled branch automatically).
LIVE_EXIT = P_EXIT
# closed-trade exit reason -> the status vocabulary the frontend/history views already understand.
# Scaled-exit (config P) reasons: targets / sma_break / stop / stop_part / pattern / eos.
_STATUS = {"target3": "HIT_TARGET", "targets": "HIT_TARGET", "trail": "HIT_STOP", "stop": "HIT_STOP",
           "stop_half": "HIT_STOP", "stop_part": "HIT_STOP", "sma_break": "HIT_STOP", "pattern": "HIT_TARGET",
           "wk20": "HIT_STOP", "wk20_half": "HIT_STOP", "blowoff": "HIT_STOP", "blowoff_half": "HIT_STOP",
           "time": "EXPIRED", "eos": "EXPIRED"}


def _active_stop(p: dict) -> float:
    """The stop the engine will actually act on for an open position.

    Under the scaled exit (config P) the engine's stop is ``p["stop"]``: the 2R tranche sets ``half_done``
    for information only and never moves ``p["trail"]``, which stays at the original stop. Reading the trail
    after the 2R tranche would hide any raised stop (0148 ratchet, ``lockin_ladder``) from the card. The two
    are equal under the live config today, so this is byte-identical until a stop-raise rule is switched on.
    The legacy half-book exit keeps its trailing stop.
    """
    if LIVE_EXIT.get("scaled_exit"):
        return float(p["stop"])
    return float(p["trail"] if p["half_done"] else p["stop"])


def _exit_stage(plan: dict, p: dict) -> dict:
    """Which tranches have actually LEFT the book, plus the one queued to leave next session.

    THE BUG THIS REPLACES. The flags were read straight off the engine's trigger state —
    `t1_done` / `pt_done` — which is set when the exit is DECIDED at the weekly close. The shares do
    not leave until Monday's open, and `frac_left` only decrements then. So a card could say
    `target_40_booked: true, pattern_40_booked: true` next to `fraction_remaining: 0.6`: two of three
    tranches reported sold while 60% was still held. BAJAJ-AUTO printed exactly that on 2026-09-04,
    and `SignalsV3`'s `trancheDone` reads these flags to decide the next action, so the card told the
    reader to hold the runner when a 40% sell order was pending.

    Derived from `frac_left` instead — the fraction still held is the only thing that knows what was
    actually sold — so the flags and `fraction_remaining` cannot disagree. They are computed against
    the SAME `plan` the card renders, so the tranche sizes have one source: the old key names baked
    in "40" while the sizes come from cfg (`tp1_frac` / `pattern_frac`), which would have quietly
    become a second lie the first time config-P was retuned.

    The queued tranche is not dropped — it moves to `pending_exit`, which says what it is and that it
    fills at the next open. That is the thing a holder needs on Saturday, and it was previously
    recoverable only from `actionability`.
    """
    # B′: a demerger multiplies frac_left by the retained ratio (the book's VALUE shrank) without
    # selling a share. Tranches are sized in shares, so progress is read in shares: frac_left / ca_scale.
    # Without this HEG's 0.37 read as 63% sold — "target booked" on a position that never sold a share.
    frac = round(float(p.get("frac_left", 1.0)) / float(p.get("ca_scale", 1.0)), 2)
    sold = round(1.0 - frac, 4)
    tol = 0.01                       # frac_left is rounded to 2dp before it gets here
    booked: dict[str, bool] = {}
    cum = 0.0
    for t in plan.get("tranches", []):
        cum += float(t.get("pct", 0)) / 100.0
        if t.get("type") in ("target", "pattern"):
            # A type can appear twice (tp1 + tp2 are both "target"); booked means the LAST one of
            # that type has cleared, which is what `cum` holds on the final pass.
            booked[t["type"]] = sold >= cum - tol
    pend = p.get("pending")
    pending = None
    if pend is not None:
        kind, reason = pend[0], pend[1]
        pending = {
            "kind": kind,                                    # "part" | "full"
            "reason": reason,                                # pattern | stop | target | trail | ...
            "fraction": (round(float(p.get("pending_frac", frac)), 2) if kind == "part" else frac),
            "fills": "next session's open",
        }
    return {
        "target_booked": bool(booked.get("target", False)),
        "pattern_booked": bool(booked.get("pattern", False)),
        "runner_open": frac > 0.01,
        "fraction_remaining": frac,
        "fraction_sold": round(sold, 2),
        "pending_exit": pending,
    }


def _exit_plan(entry, stop, sma44, exit_cfg=None):
    """The card exit plan — the stable, config-AGNOSTIC interface the UI renders. Tranches are
    DERIVED from `exit_cfg` (defaults to LIVE_EXIT), so swapping the live config changes the card
    automatically; nothing hard-codes config P's numbers.

    SCHEMA (stable):
        { "entry_pattern": str,
          "tranches": [ { "pct": int, "type": "target"|"pattern"|"runner",
                          "level": float|None,   # a price (target/runner)
                          "arm": float,           # pattern-arm price (pattern only)
                          "do": str } ] }

    entry/stop define R; sma44 is the current 44-week SMA (the runner's exit reference)."""
    cfg = (exit_cfg if exit_cfg is not None else LIVE_EXIT).get("scaled_exit")
    r = entry - stop
    smaok = sma44 == sma44                                  # not NaN

    # Non-scaled (trend) exit, e.g. the P2 revert: half at 2R, then trail the rest.
    if not cfg:
        tp = round(entry + 2.0 * r, 2)
        return {"entry_pattern": "44-week SMA pullback", "tranches": [
            {"pct": 50, "type": "target", "level": tp,
             "do": f"Sell half at Rs {tp:,.2f} (the +2R target) — a resting limit order."},
            {"pct": 50, "type": "runner", "level": round(float(sma44), 2) if smaok else None,
             "do": ("Hold the rest as a trend runner; exit on a blow-off/exhaustion week or a weekly "
                    "close below the 20-week trail.")},
        ]}

    tranches = []
    tp1_frac = int(round(cfg.get("tp1_frac", 0) * 100))
    if tp1_frac:
        lvl = round(entry + cfg["tp1_r"] * r, 2)
        tranches.append({"pct": tp1_frac, "type": "target", "level": lvl,
                         "do": f"Sell {tp1_frac}% at Rs {lvl:,.2f} (the +{cfg['tp1_r']:g}R target) — a resting limit order."})
    tp2_frac = int(round(cfg.get("tp2_frac", 0) * 100))
    if tp2_frac:
        lvl = round(entry + cfg["tp2_r"] * r, 2)
        tranches.append({"pct": tp2_frac, "type": "target", "level": lvl,
                         "do": f"Sell {tp2_frac}% at Rs {lvl:,.2f} (the +{cfg['tp2_r']:g}R target)."})
    pat_frac = int(round(cfg.get("pattern_frac", 0) * 100))
    if pat_frac:
        arm_r = cfg.get("pattern_arm_r", 2.5)
        arm = round(entry + arm_r * r, 2)
        tranches.append({"pct": pat_frac, "type": "pattern", "arm": arm,
                         "do": (f"Sell {pat_frac}% on a blow-off/exhaustion week (a new high that CLOSES in the lower "
                                f"third of its range) once price has reached Rs {arm:,.2f} (+{arm_r:g}R). The Saturday scan flags it.")})
    runner = 100 - sum(t["pct"] for t in tranches)
    if runner > 0:
        buf = cfg.get("runner_sma_buffer", 0.0)
        lvl = round(float(sma44) * (1 - buf), 2) if smaok else None
        below = f" ({int(round(buf * 100))}% below)" if buf else ""
        if smaok:
            do = (f"Hold the last {runner}% as a runner. Exit only on a weekly CLOSE below the 44-week SMA{below} "
                  f"(now ~Rs {sma44:,.2f})." if not buf else
                  f"Hold the last {runner}% as a runner. Exit only on a weekly CLOSE more than {int(round(buf*100))}% "
                  f"below the 44-week SMA (~Rs {lvl:,.2f}).")
        else:
            do = f"Hold the last {runner}% as a runner; exit on a weekly close below the 44-week SMA."
        tranches.append({"pct": runner, "type": "runner", "level": lvl, "do": do})
    return {"entry_pattern": "44-week SMA pullback", "tranches": tranches}


# FORWARD STOP RECORD (engineering, owner-approved 2026-11-19; diagnostics/research/explore/
# 2026-11-19_stop_conformance_and_fall_discriminator.md, fix option 1). Every trade's ENGINE stop, and for a
# closed trade how its exit was triggered and filled, is written by the scan that produced it to its own file,
# results/stop_record_weekly.json, which archive_weekly_snapshot.py snapshots so the value is kept as of the
# event. Before this, 39 of 58 history rows had no engine stop, so the attribution ledger inferred the R
# denominator from return / R, and 15 trades disagreed with their cards.
# It is a SEPARATE file on purpose: signals_history_weekly.json is pinned byte-for-byte by the golden master
# (tests/test_r94_golden.py, sig_hist_hash), and this record must not move it. Observation only: no signal,
# stop, exit or card value reads these fields.
# How each exit reason is triggered in the engine (run_bhanushali_weekly_rank.py):
#   weekly_close   - stop / stop_part / sma_break / pattern / time: decided on the week's last close (:1118 ff.),
#                    filled at the next session's open (:868)
#   intraday_limit - targets: resting +2R / runner-cap limits filled at the level during the session
#   absent_bars    - stale: force-closed at the last traded price after N absent sessions
#   none           - eos (marked at the end of the data, not an exit)
STOP_RECORD_FILE = "stop_record_weekly.json"
_TRIGGER_BASIS = {"targets": "intraday_limit", "stale": "absent_bars", "eos": None}


def _stop_record(*, engine_stop, reason: str | None = None, exit_date=None, exit_px=None, dates=None) -> dict:
    """The engine-side stop/exit fields for one trade (see the block comment above)."""
    out = {"engine_stop": None if engine_stop is None or engine_stop != engine_stop else round(float(engine_stop), 2),
           "engine_stop_source": "recorded", "exit_trigger_date": None, "exit_trigger_basis": None,
           "exit_fill_date": None, "exit_fill_price": None}
    if reason is None:                                     # an open position: no exit yet
        return out
    basis = _TRIGGER_BASIS.get(reason.replace("_half", ""), "weekly_close")
    xd = pd.Timestamp(exit_date).normalize() if exit_date is not None else None
    trig = None
    if basis == "weekly_close" and xd is not None and dates is not None and len(dates):
        prior = pd.DatetimeIndex(dates).normalize()
        prior = prior[prior < xd]
        trig = str(prior[-1].date()) if len(prior) else None
    elif basis in ("intraday_limit", "absent_bars") and xd is not None:
        trig = str(xd.date())
    out.update(exit_trigger_date=trig, exit_trigger_basis=basis,
               exit_fill_date=str(xd.date()) if (xd is not None and basis is not None) else None,
               exit_fill_price=round(float(exit_px), 2) if (exit_px is not None and basis is not None) else None)
    return out


def stop_record_rows(P, out, ledger, generated_at: str) -> list[dict]:
    """One row per trade of the uncapped tracker (the same population as signals_history_weekly.json)."""
    rows = []
    for r in ledger:
        rows.append({"ticker": r["tkr"], "signal_date": str(r["entry_date"])[:10], "written_at": generated_at,
                     **_stop_record(engine_stop=r.get("stop0"), reason=str(r.get("reason")), exit_date=r.get("exit_date"),
                                    exit_px=r.get("exit_px"), dates=(P.get(r["tkr"]) or {}).get("dates"))})
    for t, p in (out.get("open_positions") or {}).items():
        ed = str(p["rec"]["entry_date"])[:10] if "rec" in p else None
        rows.append({"ticker": t, "signal_date": ed, "written_at": generated_at,
                     **_stop_record(engine_stop=_active_stop(p))})
    return rows


def write_stop_record(path: Path, build) -> bool:
    """Write the forward stop record; NEVER abort the scan over it (owner 2026-11-28).

    The record is observation only. If building it raises, an empty list is written and a warning printed, so
    signals, history, analytics and the paper book still publish; every forward row then lacks a RECORDED engine
    stop, which scripts/scan_health.py reports RED after the week is committed."""
    try:
        rows = build()
        ok = True
    except Exception as exc:  # noqa: BLE001 - a reporting record must not withhold the live book
        print(f"::warning::stop record FAILED ({type(exc).__name__}: {exc}) - empty record written; "
              "scan health will show the forward rows RED", flush=True)
        rows, ok = [], False
    path.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    return ok


def run_ca_engine_pass(sd: Path, ohlcv: dict, envelope: dict, portfolio: dict, generated_at: str) -> dict | None:
    """Corporate-action engine (nq/data/ca_engine.py), run every scan for held, carded and universe names.

    Ships in SHADOW mode (config/ca_engine.json, owner decision 2026-11-29): it decides and logs to
    results/ca_events.jsonl and results/ca_shadow.json, and applies NOTHING - no price, position, stop or card
    reads its output, so the book and the golden master are unchanged. It runs after every core artifact is
    written and can never abort the scan."""
    try:
        from nq.data import ca_engine as CAE
        cfg = CAE.load_config()
        if cfg["mode"] == "auto":
            print("::warning::ca_engine.mode is 'auto' but applying is not wired in this build - running as shadow",
                  flush=True)
            cfg = dict(cfg, mode="shadow")
        positions = {t: {"shares": p.get("shares"), "entry": p.get("entry_price"), "stop": p.get("atr_stop"),
                         "target": p.get("target"), "current_price": p.get("current_price")}
                     for t, p in (portfolio.get("positions") or {}).items()}
        carded = {s["ticker"] for s in envelope.get("signals") or [] if isinstance(s, dict) and s.get("ticker")}
        names = sorted(set(ohlcv) | carded | set(positions))
        res = CAE.run_scan(names=names, vendor_ohlcv=ohlcv, positions=positions, scan_as_of=generated_at[:10],
                           results_dir=sd, cfg=cfg)
        print(res.get("summary"), flush=True)
        for q in res.get("owner_questions") or []:
            print(f"  ca_engine owner question: {q}", flush=True)
        return res
    except Exception as exc:  # noqa: BLE001 - a shadow pass must never withhold the live book
        print(f"::warning::ca_engine shadow pass FAILED ({type(exc).__name__}: {exc})", flush=True)
        return None


def run_ca_confirm_shadow(sd: Path, ohlcv: dict, portfolio: dict, generated_at: str) -> list | None:
    """Confirm-or-exit corporate-action rule, SHADOW (owner 2026-12-04; nq/data/ca_confirm.py). Writes what the rule
    WOULD do beside each live hold to results/ca_confirm_shadow.json for the owner's scan-health page. Nothing in the
    book, the cards or the live hold reads it; the live release stays the www rule. Exchange files (bc, An), the
    vendor split list and the register are fetched only when a held name has a 15% gap. Never aborts the scan."""
    path = sd / "ca_confirm_shadow.json"
    try:
        import pandas as pd
        from nq.data import ca_confirm as CC
        positions = {t: {"entry_date": p.get("entry_date")} for t, p in (portfolio.get("positions") or {}).items()}
        as_of = pd.Timestamp(generated_at[:10])
        rows = CC.shadow_positions(ohlcv, positions, {}, as_of)
        gaps = [r for r in rows if r.get("triggered")]
        missing: list = []
        if gaps:
            first = min(pd.Timestamp(r["date"]) for r in gaps)
            names = sorted({r["symbol"] for r in gaps})
            ex, missing = CC.exchange_sources(pd.bdate_range(first - pd.Timedelta(days=135), as_of))
            reg = CC.register_sources(ROOT / "data")
            ven = CC.vendor_sources(names)
            src = {n: ex.get(n, []) + reg.get(n, []) + ven.get(n, []) for n in names}
            rows = CC.shadow_positions(ohlcv, positions, src, as_of)
        rec = {"as_of": str(as_of.date()), "mode": "shadow", "rule": "confirm-or-exit v2 (owner 2026-12-06)",
               "held": len(positions), "gaps": sum(1 for r in rows if r.get("triggered")),
               "exchange_days_missing": missing, "decisions": rows}
        path.write_text(json.dumps(rec, indent=1, default=str), encoding="utf-8")
        print(f"ca confirm-or-exit (shadow): {rec['held']} held, {rec['gaps']} gap(s)", flush=True)
        return rows
    except Exception as exc:  # noqa: BLE001 - a shadow pass must never withhold the live book
        print(f"::warning::ca confirm-or-exit shadow FAILED ({type(exc).__name__}: {exc})", flush=True)
        try:
            path.write_text(json.dumps({"mode": "shadow", "error": f"{type(exc).__name__}: {exc}"}), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        return None


def live_pretrade_refusal(sd: Path, P: dict, do_download: bool):
    """The live pre-trade refusals (owner-approved live change 2026-12-02; `live_pretrade_refusal` in
    models/bhanushali_weekly/config.json; nq/data/surveillance.py). Tops up results/surveillance_record.json with
    today's GSM/ASM lists and the band lists for the panel's last sessions, then returns the engine hook. FAIL-OPEN:
    any error leaves the record as it was and the hook refuses only on the data it has (missing sessions are listed
    for scan health, AMBER). Returns None when the config block is absent (the hook is then off)."""
    try:
        cfg = json.loads((ROOT / "models" / "bhanushali_weekly" / "config.json").read_text(encoding="utf-8"))
        cfg = cfg.get("live_pretrade_refusal")
        if not cfg:
            return None
        from nq.data import surveillance as SV
    except Exception as exc:  # noqa: BLE001 - a broken config block must not withhold the book
        print(f"::warning::pre-trade refusal config unreadable ({type(exc).__name__}: {exc}) - refusals OFF", flush=True)
        return None
    rec = SV.load_record(sd / "surveillance_record.json")
    if do_download:
        try:
            sess = sorted({str(pd.Timestamp(d).date()) for s in P.values() for d in list(s["dates"])[-10:]})[-10:]
            res = SV.update_record(rec, universe=set(P), sessions=sess)
            SV.save_record(rec, sd / "surveillance_record.json")
            print(f"surveillance feed: lists {'ok' if res['lists'] else 'NOT fetched'} | band lists added "
                  f"{res['bands_added']}" + (f" | errors {res['errors']}" if res["errors"] else ""), flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"::warning::surveillance feed FAILED ({type(exc).__name__}: {exc}) - refusals use the record as it is",
                  flush=True)
    return SV.PretradeRefusal(rec, cfg["effective"], cfg)


def write_pretrade_refusals(sd: Path, pretrade, generated_at: str) -> None:
    """results/pretrade_refusals.json: every refusal this scan made and every check that failed open (scan health,
    the issued-calls record). Overwritten each scan; never aborts it."""
    try:
        rec = {"as_of": str(generated_at)[:10], "enabled": pretrade is not None}
        rec.update(pretrade.summary() if pretrade is not None else {"refused": [], "missing": []})
        (sd / "pretrade_refusals.json").write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
        print(f"pre-trade refusals: {len(rec['refused'])} refused | {len(rec['missing'])} check-session(s) failed open",
              flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"::warning::pre-trade refusal record FAILED ({type(exc).__name__}: {exc})", flush=True)


def write_issued_calls(sd: Path, envelope: dict, sig_hist: list, generated_at: str, P: dict, plog: list) -> bool:
    """Write results/issued_calls.json — every published buy card and what became of it (2026-11-28).

    The Research page reads this instead of signals_history_weekly.json, whose `signal_date` is the FILL date
    and which has no row for a card that was never filled. Reporting only: built from the cards and the
    ledger AFTER the book is decided, never read back by the engine. Like the stop record it must NEVER abort
    the scan; a failure leaves last week's record in place and says so in the Actions log."""
    try:
        from issued_calls import write_from_scan
        rec = write_from_scan(sd, envelope, sig_hist, generated_at, P, plog)
        s = rec["summary"]
        print(f"issued calls: {s['issued']} issued | {s['filled']} filled | {s['not_filled']} not filled | "
              f"{s['window_open']} window open | fill rate {s['fill_rate_pct']}%", flush=True)
        return True
    except Exception as exc:  # noqa: BLE001 - a reporting record must not withhold the live book
        print(f"::warning::issued-calls record FAILED ({type(exc).__name__}: {exc}) - results/issued_calls.json "
              "not updated this week", flush=True)
        return False


def write_paper_trades(sd: Path, led_paper: list, generated_at: str) -> bool:
    """Append the Rs 10L paper book's closed trades to results/paper_trades_10l.jsonl (owner 2026-11-28).

    `led_paper` is rebuilt from inception every scan and was never persisted. Append-only: a trade line is never
    rewritten; a later rebuild that disagrees adds a restatement line beside it. Reporting only; never aborts."""
    try:
        from paper_trades_10l import write_from_scan
        res = write_from_scan(sd, led_paper, generated_at)
        print(f"paper trades (10L): {res['appended']} appended, {res['restatements']} restatement(s)", flush=True)
        return True
    except Exception as exc:  # noqa: BLE001 - a reporting record must not withhold the live book
        print(f"::warning::paper-trades record FAILED ({type(exc).__name__}: {exc}) - "
              "results/paper_trades_10l.jsonl not appended this week", flush=True)
        return False


def write_call_tranches(sd: Path, led_all: list, elog_all: list, open_positions: dict, P: dict,
                        generated_at: str) -> bool:
    """results/call_tranches.json: every tranche of every call-record trade (owner 2026-11-29). Reporting only;
    a failure prints a warning, scan_health reports it AMBER, and the scan continues."""
    try:
        from call_tranches import write_from_scan
        rec = write_from_scan(sd, led_all, elog_all, open_positions, P, generated_at)
        print(f"call tranches: {len(rec['trades'])} trades | closes {rec['close_source_counts']}"
              + (f" | bhavcopy unavailable: {rec['bhavcopy_unavailable']}" if rec.get("bhavcopy_unavailable") else ""),
              flush=True)
        return True
    except Exception as exc:  # noqa: BLE001 - a reporting record must not withhold the live book
        print(f"::warning::call-tranches record FAILED ({type(exc).__name__}: {exc}) - "
              "results/call_tranches.json not written this week", flush=True)
        return False


def refresh_dividends(sd: Path, envelope: dict, generated_at: str) -> bool:
    """Append new dividends for issued-call names from the NSE corporate-actions listing (owner 2026-11-29),
    before the issued-calls record reads them. Display only; never aborts."""
    try:
        import json as _json
        from dividends_feed import refresh
        rec = Path(sd) / "issued_calls.json"
        syms = {r["ticker"] for r in (_json.loads(rec.read_text(encoding="utf-8")).get("rows") or [])} if rec.exists() else set()
        syms |= {s.get("ticker") for s in (envelope or {}).get("signals") or [] if s.get("ticker")}
        res = refresh(syms, "2026-06-25", generated_at, retrieved=generated_at)
        print(f"dividends: {res['appended']} appended" + (f" | {res['unavailable']}" if res["unavailable"] else ""), flush=True)
        _dividend_status(sd, generated_at, res["unavailable"] is None, res["unavailable"], res["appended"])
        return res["unavailable"] is None
    except Exception as exc:  # noqa: BLE001
        print(f"::warning::dividend refresh FAILED ({type(exc).__name__}: {exc})", flush=True)
        _dividend_status(sd, generated_at, False, f"{type(exc).__name__}: {exc}", 0)
        return False


def _dividend_status(sd: Path, generated_at: str, ok: bool, reason, appended: int) -> None:
    """BUILD 8 (owner 2026-12-08): the dividend source (www.nseindia.com) may refuse a GitHub Actions runner; the
    outcome is written to results/dividends_feed_status.json so scan_health reports a failure as AMBER instead of
    leaving only a log warning. Never raises."""
    try:
        import json as _json
        (Path(sd) / "dividends_feed_status.json").write_text(_json.dumps(
            {"generated_at": generated_at, "ok": bool(ok), "reason": None if ok else str(reason),
             "appended": int(appended), "source": "www.nseindia.com corporate-actions API"}, indent=1) + "\n",
            encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"::warning::dividend status not written ({type(exc).__name__}: {exc})", flush=True)


MIDCAP150_TRI = ROOT / "diagnostics" / "research" / "benchmarks" / "tri" / "nifty_midcap_150_tri.csv"


def update_midcap150_tri(path: Path = None) -> bool:
    """Top up the Nifty Midcap 150 TRI (the Research page's benchmark) from niftyindices.com, append-only and
    incremental, BEFORE the issued-calls record reads it (owner 2026-11-29). Reuses the lifecycle fetcher.
    Display-only input: the engine never reads it. Never aborts; scan_health flags it AMBER when stale."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "update_records", ROOT / "pipelines" / "lifecycle" / "update_records.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        s = mod.update_tri(path or MIDCAP150_TRI, "NIFTY MIDCAP 150")
        last = s.index.max().strftime("%Y-%m-%d") if len(s) else None
        print(f"midcap 150 TRI: last row {last}", flush=True)
        return last is not None
    except Exception as exc:  # noqa: BLE001 - a benchmark gap must not withhold the live book
        print(f"::warning::midcap 150 TRI top-up FAILED ({type(exc).__name__}: {exc}) - excess returns use the last "
              "committed row", flush=True)
        return False


def _record_stop(entry: float, week_low: float) -> float:
    """The stop the RECORD will actually use for a fill at ``entry`` — constitution D5 parity.

    The engine does NOT stop at the raw signal-week low: `LIVE_DISCIPLINE['max_risk_pct']` lifts it
    to ``max(week_low, entry x (1 - max_risk_pct))`` (run_bhanushali_weekly_rank.py, the sizing
    block). The buy card used to print the RAW low, so the owner sized off a wider stop than the
    book, rested a +2R limit at a different price, and ran a different R than the record booked.
    Reading LIVE_DISCIPLINE here (rather than hard-coding 0.10) keeps the card on the same single
    swap point as the engine, so a discipline change can never desynchronise them again."""
    mrp = LIVE_DISCIPLINE.get("max_risk_pct")
    st = float(week_low)
    if mrp is not None:
        st = max(st, float(entry) * (1.0 - float(mrp)))
    return st


# Body/range threshold below which a signal week is an INDECISION candle. Measured 2026-08-11 on the
# touch44 substrate: tiny-body (<0.25) weeks average +0.03R vs +0.39R for solid-body (>0.45) weeks,
# monotone across three buckets. Surfaced as a conviction FLAG only — it changes no traded value and
# is not a filter; adopting it as a screen would need the full gate (it is adjacent to the killed
# 0098 wide-candle-reject / body-gain-cap levers, so cite-and-narrow).
LOW_CONVICTION_BODY_RATIO = 0.25
# Don't-chase ceiling: buying more than this fraction above the modelled entry meaningfully distorts
# R (a 3% chase on a ~9% stop eats ~0.3R and walks toward the +2R target). Capped by the band top.
NO_CHASE_FRAC = 0.03


def _sig_week_oc(s, fri_idx):
    """Signal-week (open, close) reconstructed from the daily arrays — NOT from `last_signal`.

    Kept out of the engine's `last_signal` on purpose: that dict is captured by the r94 golden
    fixture, so adding a field there breaks byte-identity. The card builder already holds the daily
    o/c arrays, so the body/range flag is computed live here with zero engine change.
    """
    try:
        dates = pd.DatetimeIndex(s["dates"])
        iso = dates[fri_idx].isocalendar()
        i = int(fri_idx)
        while i > 0:                                            # walk back to the week's first bar
            p = dates[i - 1].isocalendar()
            if (p.year, p.week) != (iso.year, iso.week):
                break
            i -= 1
        return float(s["o"][i]), float(s["c"][fri_idx])
    except Exception:                                          # noqa: BLE001 — flag is optional
        return None, None


def _entry_week_open(s, fri_idx):
    """The open of the first trading day AFTER the signal Friday — the Monday of the entry week.

    This is the price the forward book models a fill at: the signal fires on the setup week's Friday
    (`fri_idx`), and the trade is entered the following week. The first bar after the signal Friday is
    that week's first session (Monday, or the first open one if Monday is a holiday), so its open is
    the modelled entry. Returns None for a FRESH signal whose entry week has not opened yet (fri_idx
    is the last bar), which is the honest state — there is no modelled fill until the week opens.

    Reconstructed from the daily arrays, deliberately NOT stored on `last_signal` (the r94 golden
    fixture snapshots that dict; a field there would break byte identity).
    """
    try:
        j = int(fri_idx) + 1
        return round(float(s["o"][j]), 2) if j < len(s["o"]) else None
    except Exception:                                          # noqa: BLE001 — display-only
        return None


def _buy_guidance(entry: float, lo: float, hi: float, wo, wc) -> dict:
    """Precise execution guidance for a wide signal-week band. ADDITIVE — no traded value changes.

    `entry_low`/`entry_high` remain the raw band; this adds a TIGHT buy zone and a no-chase ceiling
    so a user does not fill at the top of a 5-10% band and get caught by the pullback, nor buy near
    the low (which is the stop, i.e. buying into weakness).
    """
    band_w = (hi - lo) / entry * 100.0 if entry > 0 else 0.0
    out = {
        # buy from the modelled entry up to a small chase; never below entry (that is toward the stop)
        "buy_zone_low": round(entry, 2),
        "buy_zone_high": round(min(hi, entry * (1.0 + NO_CHASE_FRAC)), 2),
        "no_chase_above": round(entry * (1.0 + NO_CHASE_FRAC), 2),
        "band_width_pct": round(band_w, 1),
        "band_is_wide": bool(band_w > 10.0),
    }
    # conviction flag needs the signal-week open/close; omit cleanly if absent (older P without wo/wc)
    if wo is not None and wc is not None and hi > lo:
        body_ratio = abs(float(wc) - float(wo)) / (hi - lo)
        out["body_ratio"] = round(body_ratio, 3)
        out["signal_conviction"] = "low" if body_ratio < LOW_CONVICTION_BODY_RATIO else "normal"
    return out


def capture_signal_axes(P, mem, generated_at, source, path=None, now=None):
    """Append the three producer-side quality axes of every LIVE signal to the write-once capture log.

    Independent of the Saturday archive: runs right after the panel is built, BEFORE any engine
    backtest, so a run that later halts (e.g. an ADR-0013 seam escalation) has still logged them.

    Same value as the FRESH card, by construction. For each name this applies build_envelopes'
    own membership filter and its own helpers to the same `last_signal`: body_ratio /
    signal_conviction come from `_buy_guidance(..., *_sig_week_oc(s, fri_idx))` (signal-week
    open/close/high/low, all fixed once the signal Friday has closed), crs_rank is
    `round(ls["rank"], 4)`, the rank stored when the signal was generated. None of these inputs
    moves after the signal week, so a later run of this function reads the same at-signal numbers.

    Retroactive signals are NOT captured: only a signal whose entry window is still open at
    `generated_at` (buy_window_until >= as-of date) is live. A from-inception rebuild placing a
    past signal in a past week (ADR-0017) is therefore excluded; prereg forbids backfill.

    Returns the records newly written (key already logged -> untouched).
    """
    import signal_axes_capture as SAC
    from nq.data.membership import ticker_in_index_on
    as_of = pd.Timestamp(generated_at).normalize()
    recs = []
    for t, s in P.items():
        ls = s.get("last_signal")
        if not ls:
            continue
        fri = pd.Timestamp(s["dates"][ls["fri_idx"]])
        if mem is not None and not ticker_in_index_on(t, fri.date(), mem):
            continue
        if (fri + pd.Timedelta(days=7)).normalize() < as_of:
            continue                                           # entry window closed: retroactive/stale
        lo, hi = ls["lo"], ls["hi"]
        g = _buy_guidance((lo + hi) / 2.0, lo, hi, *_sig_week_oc(s, ls["fri_idx"]))
        if "body_ratio" not in g:                              # no signal-week o/c: nothing to record
            continue
        recs.append({"ticker": t, "signal_date": str(fri.date()),
                     "body_ratio": g["body_ratio"], "signal_conviction": g["signal_conviction"],
                     "crs_rank": round(float(ls.get("rank", 0.0)), 4),
                     "as_of": str(as_of.date()), "source": source,
                     "captured_at": now or SAC.now_utc()})
    return SAC.append_write_once(path or SAC.capture_path(RESULTS_DIR), recs)


def _ext_flags(entry: float, sma44: float) -> dict:
    """Extension vs the signal-week 44w SMA + whether the RECORD would refuse this fill.

    `LIVE_DISCIPLINE['ext_cap']` makes the engine SKIP a fill priced more than ext_cap above the
    signal-week SMA. A card with no such flag can tell the owner to buy a name the book will never
    record (constitution D5 / D4 compounding). Surfaced, never enforced on the card — the engine
    remains the only place the rule is applied."""
    cap = LIVE_DISCIPLINE.get("ext_cap")
    if cap is None or sma44 != sma44 or sma44 <= 0:
        return {}
    return {"ext_pct_over_sma44": round((entry / sma44 - 1.0) * 100, 2),
            "ext_cap_pct": round(float(cap) * 100, 2),
            "record_would_skip_as_extended": bool(entry > sma44 * (1.0 + float(cap)))}


MIN_ZONE_ATR = 0.5               # C2 (owner 2026-12-08): the printed buy zone is at least this many weekly ATR13 wide


def _signal_atr13(s, fri_idx):
    """Weekly ATR13 at the signal week (the one hybrid R uses), or None: a missing ATR leaves the zone as it was."""
    try:
        import call_metrics as CM
        j = int(fri_idx) + 1
        a = CM.weekly_atr13_at(s["dates"][:j], s["h"][:j], s["l"][:j], s["c"][:j],
                               str((pd.Timestamp(s["dates"][j - 1]) + pd.Timedelta(days=7)).date()))
        return float(a) if a is not None and a == a and a > 0 else None
    except Exception:  # noqa: BLE001 - display-only
        return None


def _min_zone_guidance(guide: dict, entry: float, stop: float, sma44: float, atr13) -> dict:
    """C2 (owner 2026-12-08): widen a thin buy zone DOWNWARD to MIN_ZONE_ATR weekly ATR13, never to or below the stop,
    and never print a zone above the no-chase price (SMA44 x (1 + ext_cap)). Display only: the engine's fill range is
    the signal-week candle and is unchanged. {} for a card C1 handles (entry above the no-chase price)."""
    lo, hi = guide.get("buy_zone_low"), guide.get("buy_zone_high")
    if lo is None or hi is None:
        return {}
    out, cap = {}, LIVE_DISCIPLINE.get("ext_cap")
    if cap is not None and sma44 == sma44 and sma44 > 0:
        ceiling = sma44 * (1.0 + float(cap))
        if entry > ceiling:
            return {}
        c = math.floor(ceiling * 100 + 1e-6) / 100.0
        if hi > c:
            hi = out["buy_zone_high"] = round(max(c, lo), 2)
        if guide.get("no_chase_above") is not None and guide["no_chase_above"] > c:
            out["no_chase_above"] = round(c, 2)
    if atr13 and hi - lo < MIN_ZONE_ATR * atr13:
        new_lo = round(max(hi - MIN_ZONE_ATR * atr13, stop + 0.01), 2)
        if new_lo < lo:
            out["buy_zone_low"] = new_lo
    return out


def _dip_only_guidance(entry: float, stop: float, week_low: float, week_high: float, sma44: float) -> dict:
    """C1 (owner 2026-12-13): a card whose entry is ABOVE the no-chase price cannot be bought where it stands, so it
    prints no normal buy zone. It prints the exact opens the RECORD would fill: strictly above the card's stop and the
    signal-week low, strictly below the signal-week high, and at or below SMA44 x (1 + ext_cap) (the engine's in-range
    branch, its no-fill-at-or-below-stop guard and its ext_cap test). Both ends are whole paise and inclusive: the
    "buffer" above the stop is one paisa, because the engine's test is strict. Display only: the card is still
    issued and the engine is not told anything. {} when the entry is at or below the no-chase price."""
    cap = LIVE_DISCIPLINE.get("ext_cap")
    if cap is None or sma44 != sma44 or sma44 <= 0 or not entry > sma44 * (1.0 + float(cap)):
        return {}
    eps = 1e-6                                              # float noise at a whole paisa, far below one
    ceiling = sma44 * (1.0 + float(cap))
    floor_px = _record_stop(entry, week_low)               # the engine's own unrounded card stop, not the printed one
    lo = (math.floor(floor_px * 100 + eps) + 1) / 100.0
    hi = min(math.floor(ceiling * 100 + eps) / 100.0, (math.ceil(week_high * 100 - eps) - 1) / 100.0)
    head = "Not buyable at current price."
    if lo > hi:                                             # the stop sits at or above the no-chase price
        return {"buy_zone_low": None, "buy_zone_high": None, "no_chase_above": round(hi, 2), "buy_only_if_dips": True,
                "buy_note": f"{head} No open in the buy window can be filled; stop {stop:.2f}."}
    return {"buy_zone_low": round(lo, 2), "buy_zone_high": round(hi, 2), "no_chase_above": round(hi, 2),
            "buy_only_if_dips": True,
            "buy_note": f"{head} Buy only if it opens between {lo:.2f} and {hi:.2f} during the buy window; "
                        f"stop {stop:.2f}."}


def _sma44_now(P, t, p=None):
    """The most recent 44-week SMA for ticker t (the runner's exit reference).

    Pass the open position `p` when there is one: after a demerger (B′) the position's runner is
    judged on its demerger-adjusted series (`ca_view`), and the raw series' SMA — dragged down by
    43 pre-cliff weeks — would print a runner level the engine is not using."""
    wa = ((p or {}).get("ca_view") or P[t]).get("wsma_at") or {}
    vals = [v for v in wa.values() if v == v]
    return vals[-1] if vals else float("nan")


def _last(P, t, key):
    arr = P[t][key]
    return arr[-1]


def _compute_regime(P, mem, as_of):
    """Market breadth + 10-bar strength across the CURRENT index universe.

    Real and PIT-safe: uses only each name's close series up to `as_of` (no
    look-ahead). Breadth = advancers − decliners on the latest bar. Strength =
    % of names trading above their trailing 10-bar mean (0–100). Status is a
    simple BULL/BEAR/CHOPPY read off the two. VIX stays 0 here — the dashboard
    overlays the live INDIA VIX quote (the universe cache carries no VIX bar).
    """
    from nq.data.membership import ticker_in_index_on
    d = pd.Timestamp(as_of).date()
    adv = dec = above = total = 0
    for t, s in P.items():
        c = s.get("c")
        if c is None or len(c) < 11:
            continue
        if mem is not None and not ticker_in_index_on(t, d, mem):
            continue
        try:
            last = float(c[-1]); prev = float(c[-2])
            win = [float(x) for x in c[-10:]]
            sma10 = sum(win) / len(win)
        except (TypeError, ValueError, IndexError):
            continue
        total += 1
        if last > prev:
            adv += 1
        elif last < prev:
            dec += 1
        if last > sma10:
            above += 1
    if not total:
        return {"status": "UNKNOWN", "strength": 0, "vix": 0, "breadth": 0}
    breadth = adv - dec
    strength = round(100.0 * above / total)
    if strength >= 60 and breadth > 0:
        status = "BULL"
    elif strength <= 40 and breadth < 0:
        status = "BEAR"
    else:
        status = "CHOPPY"
    return {"status": status, "strength": int(strength), "vix": 0, "breadth": int(breadth)}


def _event_calendar():
    """The banked PIT results calendar, for the DISPLAY-ONLY event-proximity badge.

    Never a selection or sizing input — usage of this signal as a rule is closed twice over
    (0121 skip/deferral, 0129 sizing). A missing/unreadable feed degrades to no badge; it must
    never take the Saturday publish down over an informational field.
    """
    try:
        from nq.data.delivery import apply_alias_map
        from nq.data.earnings import EARNINGS_RAW_PATH, build_event_table
        if not EARNINGS_RAW_PATH.exists():
            return None
        return build_event_table(apply_alias_map(pd.read_parquet(EARNINGS_RAW_PATH)))
    except Exception as e:                                          # noqa: BLE001 — display-only
        print(f"[event-badge] calendar unavailable ({e}); cards render without the badge")
        return None


def _event_badge(ev_cal, ticker, signal_friday):
    """Per-card badge lookup; any failure degrades to no badge (display-only field)."""
    try:
        from nq.data.earnings import card_event_badge
        return card_event_badge(ev_cal, ticker, signal_friday)
    except Exception:                                               # noqa: BLE001 — display-only
        return None


def build_envelopes(P, out, ledger, out_paper, generated_at, mem=None, pretrade_record=None):
    """Map the live state to the dashboard envelope.

    `out` / `ledger` = the UNCAPPED signal ledger (every signal tracked) — drives the OPEN buy cards,
    the HOLD/EXIT cards, and the completed history. `out_paper` = the ₹10L paper book, used ONLY for
    the NAV/equity portfolio. Buy-signals come from the latest completed week (P[t]['last_signal']),
    minus any name already being followed as a HOLD/EXIT card.
    """
    from nq.data.membership import ticker_in_index_on
    ev_cal = _event_calendar()
    signals = []
    degenerate: list[dict] = []        # signals refused by the degenerate-stop guard, for scan_health
    for t, s in P.items():
        ls = s.get("last_signal")
        if not ls:
            continue
        fri = pd.Timestamp(s["dates"][ls["fri_idx"]])
        if mem is not None and not ticker_in_index_on(t, fri.date(), mem):
            continue                                           # only currently-listed index members
        lo, hi = ls["lo"], ls["hi"]
        cur = float(_last(P, t, "c"))
        entry = round(cur if lo < cur < hi else (lo + hi) / 2.0, 2)   # buy inside the band
        # CONSTITUTION D5 — card/record parity. The stop is the one the RECORD will use (the
        # discipline-lifted stop), not the raw signal-week low, so the card's R, its +2R target and
        # every exit tranche are the same arithmetic the book will book. The raw low is still
        # surfaced (stop_week_low) because it is the taught rule's reference.
        sma_sig = _sma44_now(P, t)
        stop = round(_record_stop(entry, lo), 2)
        # DEGENERATE-STOP GUARD (owner amendment 2026-11-17, forward/amendments/). A stop sitting inside
        # MIN_STOP_DISTANCE of the entry is a DATA ERROR, not a trade: it prices a position off a risk basis of a
        # few paise, so a normal rupee loss books as a three-figure R and the sizing arithmetic is meaningless.
        # It has happened once in 5.5 years (VMART 2019-05-06, Rs 0.05 basis, -389.751R on a -Rs 8,041 loss) and
        # never live. Such a signal is NOT TAKEN, and it is surfaced RED by scan_health so the bad bar gets fixed
        # rather than silently absorbed. entry <= stop is the same failure and is caught by the same test.
        if entry - stop < MIN_STOP_DISTANCE * entry:
            degenerate.append({"ticker": t, "signal_date": str(fri.date()), "entry": entry, "stop": stop,
                               "stop_distance_pct": round((entry - stop) / entry * 100, 4),
                               "signal_week_low": round(float(lo), 2)})
            continue
        guide = _buy_guidance(entry, lo, hi, *_sig_week_oc(s, ls["fri_idx"]))
        guide.update(_min_zone_guidance(guide, entry, stop, sma_sig, _signal_atr13(s, ls["fri_idx"])))        # C2
        signals.append({
            "ticker": t, "entry": entry, "stop": stop,
            "stop_week_low": round(lo, 2),        # the taught rule's raw reference (informational)
            "target": round(entry + TARGET_R * (entry - stop), 2),
            **_ext_flags(entry, sma_sig),
            "entry_low": round(lo, 2), "entry_high": round(hi, 2),
            # EXECUTION GUIDANCE (additive, 2026-08-11). The band [entry_low, entry_high] is the
            # signal-week low..high and is 8.9% wide at the median (42% of signals >10%). `entry_low`
            # is the STOP reference, NOT a buy price — buying near it is buying into weakness (the
            # early-dip finding: trades that dip after entry are the losers). So surface a TIGHT buy
            # zone centred on the modelled entry and a ceiling not to chase past. Nothing traded
            # changes: `entry`/`stop`/`target`/bands stay byte-identical; these are display fields.
            **guide,
            **_dip_only_guidance(entry, stop, lo, hi, sma_sig),   # C1: {} unless the entry is above the no-chase price
            # Modelled fill for the P&L tracker: the Monday open of the entry week (the week the buy
            # was indicated). The card's live P&L is (current − this) when the user has not recorded
            # an actual fill. None until the entry week opens.
            "entry_week_open": _entry_week_open(s, ls["fri_idx"]),
            "current_price": round(cur, 2), "close": round(cur, 2),
            "signal_date": str(fri.date()),                    # the just-closed setup week (stable)
            # Entry window is the FULL trading week AFTER the setup Friday (buy Mon–Fri). The
            # dashboard/backend reads buy_window_until to keep the signal actionable all week —
            # WITHOUT it the backend falls back to the momentum 2-calendar-day rule and wrongly
            # flags a Friday signal BUY_CLOSED by Monday. fri is always a Friday, so +7d = next Fri.
            "buy_window_until": str((fri + pd.Timedelta(days=7)).date()),
            "hold_days": HOLD_DAYS_DISPLAY,
            # CRS-rank fill priority (finding 0038): fund strongest-first. A-grade = top 5 by rank.
            "crs_rank": round(float(ls.get("rank", 0.0)), 4),
            "grade": "B", "tier": "signal", "status": "FRESH",
            "buy_window": "buy Mon–Fri this week, at the open inside the band [low, high] — fund strongest CRS rank first",
            # config-P surfacing: the entry pattern + the full 3-tranche exit plan with price levels.
            "pattern": "44-week SMA pullback",
            "exit_plan": _exit_plan(entry, stop, sma_sig),
        })
        # ADDITIVE ONLY — information at decision time; no rule change, no printed field touched
        # (constitution D5 parity: entry/stop/target/bands/tranches are byte-identical). The key is
        # OMITTED rather than set to None when nothing is announced, so a card with no event is
        # byte-identical to before this feature existed — that is what keeps the R94 golden master
        # (constitution M1) green without regenerating its fixture. The measured cost is real
        # (finding 0120) but every USAGE of it is closed: 0121 killed skip/deferral, 0129 killed
        # sizing — the engine acts on this nowhere.
        badge = _event_badge(ev_cal, t, fri) if ev_cal is not None else None
        if badge:
            signals[-1]["event_proximity"] = badge
        # LIVE PRE-TRADE REFUSAL (owner 2026-12-02): say on the card when the engine will refuse the fill. The key is
        # OMITTED when nothing applies, so an unflagged card is byte-identical (the R94 golden stays green).
        if pretrade_record is not None:
            try:
                from nq.data.surveillance import card_flag
                _flag = card_flag(pretrade_record, t, generated_at)
            except Exception:  # noqa: BLE001 - display-only
                _flag = None
            if _flag:
                signals[-1]["pretrade_refusal"] = _flag
    # strongest-first on the page; top-5 flagged A so the grade filter surfaces the priority names
    signals.sort(key=lambda x: -x["crs_rank"])
    for j, sg in enumerate(signals):
        sg["grade"] = "A" if j < 5 else "B"
    # Grade-A only (owner rule): drop Grade-B buy cards entirely — only the top-5-CRS names show.
    signals = [s for s in signals if s["grade"] == "A"]
    # A name FOLLOWED as a hold from a PRIOR week must not also show as a fresh buy. But a name that
    # only just ENTERED this (still-incomplete) week is inside its buy window — keep it as a BUY card
    # (with its range), NOT a HOLD (fault 2026-07-13: a mid-week/Monday-data run showed every name as
    # HOLD with no buy range, because the uncapped tracking book had 'entered' the week's signals).
    gen = pd.Timestamp(generated_at)
    # data ends before the week's last session => this week not yet closed. Holiday-aware (the same test
    # the engine's exits use), so a Thursday before a Friday holiday is a closed week, not an open one.
    cur_week_open = not R94.week_closed_at(gen)
    cur_week_start = (gen - pd.Timedelta(days=int(gen.weekday()))).normalize()   # Monday of gen's week

    def _entered_this_week(p):
        ed = p.get("rec", {}).get("entry_date")
        return cur_week_open and ed is not None and pd.Timestamp(ed) >= cur_week_start

    held_prior = {t: p for t, p in out["open_positions"].items() if not _entered_this_week(p)}
    signals = [s for s in signals if s["ticker"] not in set(held_prior)]

    # ── held positions (entered in a PRIOR week) -> HOLDING cards ("Bought on <date>"), or SELL cards
    # when the weekly close decided an exit (pending -> executes Monday open). The Saturday run tells
    # the owner exactly which held signals to SELL on Monday, on the same card the buy came from. ──
    for t, p in held_prior.items():
        s = P[t]
        cur = float(_last(P, t, "c"))
        entry = float(p["en"])
        stop = _active_stop(p)
        bought = str(p["rec"]["entry_date"])[:10] if "rec" in p else None
        rec = {
            "ticker": t, "entry": round(entry, 2), "stop": round(stop, 2),
            "target": round(float(p["tp2"]), 2), "current_price": round(cur, 2),
            "close": round(cur, 2), "signal_date": bought, "bought_date": bought,
            "qty": round(float(p["sh"]), 2), "fill_price": round(entry, 2),
            "nq_position_id": f"{t}__{bought}",              # -> frontend 'holding' action
            "grade": "A",   # only Grade-A signals are ever entered now, so every hold is A
            "hold_days": HOLD_DAYS_DISPLAY,
            "tier": "signal", "status": "ACTIVE",
            # config-P surfacing: the exit plan + which tranches have already booked (exit_stage).
            "pattern": "44-week SMA pullback",
            "exit_plan": (_plan := _exit_plan(entry, float(p["stop"]), _sma44_now(P, t, p))),
            # Derived from frac_left against `_plan`, so the booking flags and fraction_remaining
            # cannot disagree, and a queued-but-unfilled tranche reads as pending rather than booked.
            "exit_stage": _exit_stage(_plan, p),
        }
        if p.get("ca_notes"):
            # B′ — additive, and OMITTED when there is none, so every other card is byte-identical.
            # The entry/stop/target above are already re-based; this says why they moved.
            rec["corporate_actions"] = p["ca_notes"]
        if p.get("ca_hold"):
            # CORPORATE-ACTION HOLD: frozen by the engine; no exit is issued until the owner resolves it.
            h = p["ca_hold"]
            rec["actionability"] = "REVIEW_CORPORATE_ACTION"
            rec["ca_hold"] = h
            rec["why"] = (f"Price {'opened' if h['leg'] == 'open' else 'closed'} {abs(h['move_pct']):.1f}% below "
                          f"the prior close on {h['date']} ({h['prior_close']:,.2f} -> {h['price']:,.2f}) with no "
                          "corporate action on record. Check the exchange's corporate announcements: a demerger "
                          "or spin-off means you hold new shares and should NOT sell on this price; a genuine "
                          "fall means the normal stop applies. The book holds this position until it is "
                          "recorded either way.")
        elif p.get("data_quarantine"):
            # DATA QUARANTINE: the price series failed the data guards. The engine froze the position (no
            # fill, no ratchet, no new exit decision); an exit ALREADY decided from good data is still
            # surfaced. The stop cannot be judged on suspect prices, so the owner is told to check.
            _pend = p["pending"]
            rec["actionability"] = "EXIT_REQUIRED" if _pend is not None else "REVIEW_DATA_QUARANTINE"
            rec["data_quarantine"] = {"since_last_good": p["data_quarantine"],
                                      "reason": "price data failed the data-integrity guards"}   # main() fills the specific reason
            rec["why"] = ("DATA SUSPECT - check whether your stop has been hit at your broker. This name's "
                          "price data failed the data-integrity guards this week, so the book cannot judge "
                          f"it: it holds the position and keeps the stop at {stop:,.2f}, its value at the last "
                          f"good scan ({p['data_quarantine']}), and values it at its last good close.")
            if _pend is not None:
                rec["why"] += (f" An exit was ALREADY decided from good data ({_pend[1]}): carry it out at "
                               "Monday's open as instructed.")
                if str(_pend[1]).startswith("stop"):
                    rec["status"] = "HIT_STOP"
        elif p["pending"] is not None:                        # Friday close said EXIT -> act Monday open
            act, reason = p["pending"]
            rec["actionability"] = "EXIT_REQUIRED"
            if act == "part" and reason == "pattern":         # blow-off exhaustion -> book the 40% pattern tranche
                rec["status"] = "HIT_TARGET"
                rec["why"] = ("Blow-off/exhaustion week detected — SELL the 40% pattern tranche at Monday's "
                              "open. Keep the 20% runner until a weekly close below the 44-week SMA.")
            elif reason.startswith("stop"):
                rec["status"] = "HIT_STOP"
                rec["why"] = "Weekly close below the stop — SELL the remaining position at Monday's open."
            elif reason == "sma_break":
                rec["status"] = "HIT_STOP"
                rec["why"] = ("Weekly close below the 44-week SMA — the runner's trend has broken. SELL the "
                              "remaining position at Monday's open.")
            else:
                rec["status"] = "ACTIVE"
                rec["why"] = f"Weekly close triggered an exit ({reason}) — SELL the remaining position at Monday's open."
        signals.append(rec)

    # ── held positions ──
    positions = {}
    hist_active = []
    for t, p in out["open_positions"].items():
        cur = float(_last(P, t, "c"))
        entry = float(p["en"])
        stop = _active_stop(p)
        shares = float(p["sh"])
        ed = str(p["rec"]["entry_date"])[:10] if "rec" in p else None
        pct = round((cur / entry - 1) * 100, 2) if entry else 0.0
        days = int(p["weeks"] * 5)
        positions[t] = {
            "entry_date": ed, "entry_price": round(entry, 2), "shares": round(shares, 2),
            "position_size": round(shares * entry, 2), "atr_stop": round(stop, 2),
            "target": round(float(p["tp2"]), 2), "current_price": round(cur, 2),
            "current_value": round(shares * cur, 2), "unrealised_pnl": round(shares * (cur - entry), 2),
            "unrealised_pnl_pct": pct, "days_held": days,
        }
        hist_active.append({
            "ticker": t, "signal_date": ed, "status": "ACTIVE", "entry": round(entry, 2),
            "stop": round(stop, 2), "target": round(float(p["tp2"]), 2), "current_price": round(cur, 2),
            "close_price": round(cur, 2), "pnl_pct": pct, "return_pct": pct,
            "days_since": days, "hold_days": days,
        })

    # ── closed trades -> history + analytics ──
    led = pd.DataFrame(ledger)
    hist_closed = []
    for _, r in led.iterrows():
        entry = float(r["entry"]); exitpx = float(r["exit_px"])
        ret_pct = round((exitpx / entry - 1) * 100, 2) if entry else 0.0
        hist_closed.append({
            "ticker": r["tkr"], "signal_date": str(r["entry_date"])[:10],
            "status": _STATUS.get(str(r["reason"]).replace("_half", ""), "EXPIRED"),
            "entry": round(entry, 2), "close_price": round(exitpx, 2),
            "close_date": str(r["exit_date"])[:10], "return_pct": ret_pct, "pnl_pct": ret_pct,
            "r_multiple": round(float(r["R"]), 2), "net_pnl": round(float(r["net_pnl"]), 2),
            "days_since": int(r["held_weeks"] * 5), "hold_days": int(r["held_weeks"] * 5),
            "exit_reason": str(r["reason"]),
        })
    sig_hist = hist_closed + hist_active
    # CLOSED trades only — open positions are NOT counted here (DEFINITIONS_REGISTER §4, §5).
    # `win_rate` and `avg_r` below therefore inherit a young-book bias: on a trend book losers stop
    # out fast while winners stay open for months, so both read LOW until winners mature.
    n_closed = len(led)
    wins = int((led["R"] > 0).sum()) if n_closed else 0
    analytics = {
        "total_signals": len(sig_hist), "total_closed": n_closed, "active": len(positions),
        "win_rate": round(wins / n_closed * 100, 1) if n_closed else None,
        "avg_return_pct": round(float(pd.Series([h["return_pct"] for h in hist_closed]).mean()), 2) if n_closed else None,
        "avg_r": round(float(led["R"].mean()), 2) if n_closed else None,
    }

    # ── portfolio + NAV curve — the ₹10L PAPER book (kept for the owner's reference), NOT the
    #    uncapped ledger. Its positions are only the capital-constrained subset ₹10L could fund. ──
    paper_positions = {}
    for t, p in out_paper["open_positions"].items():
        cur = float(_last(P, t, "c")); entry = float(p["en"])
        stop = _active_stop(p); shares = float(p["sh"])
        ed = str(p["rec"]["entry_date"])[:10] if "rec" in p else None
        pct = round((cur / entry - 1) * 100, 2) if entry else 0.0
        paper_positions[t] = {
            "entry_date": ed, "entry_price": round(entry, 2), "shares": round(shares, 2),
            "position_size": round(shares * entry, 2), "atr_stop": round(stop, 2),
            "target": round(float(p["tp2"]), 2), "current_price": round(cur, 2),
            "current_value": round(shares * cur, 2), "unrealised_pnl": round(shares * (cur - entry), 2),
            "unrealised_pnl_pct": pct, "days_held": int(p["weeks"] * 5),
        }
        if p.get("ca_notes"):
            # entry_price is re-based and the spun-off value is already in cash — say so on the row.
            paper_positions[t]["corporate_actions"] = p["ca_notes"]
        if p.get("data_quarantine"):
            # DATA QUARANTINE: held, frozen, never exited on suspect data; the stop is the last good one.
            paper_positions[t]["data_quarantine"] = {"since_last_good": p["data_quarantine"],
                                                     "reason": "price data failed the data-integrity guards"}
    curve = out_paper["curve"]
    nav = float(out_paper["equity"])
    peak = float(curve.cummax().iloc[-1]) if len(curve) else nav
    portfolio = {"cash": round(float(out_paper["cash"]), 2), "peak_value": round(peak, 2),
                 "total_value": round(nav, 2), "n_positions": len(paper_positions),
                 # `total_trades` counts CLOSED trades only (it is n_closed). With n_positions open
                 # alongside it, positions-taken-since-inception = total_trades + n_positions.
                 # The name is kept because it is a published field in results/output_contracts.json;
                 # renaming it is a contract change, not a wording fix (DEFINITIONS_REGISTER §4).
                 # The Oct-1 gate does NOT read this key — it reads analytics `total_closed`.
                 "total_trades": n_closed, "positions": paper_positions}
    hist_df = (curve.rename("total_value").rename_axis("date").reset_index()
               if len(curve) else pd.DataFrame({"date": [], "total_value": []}))

    envelope = {
        "generated_at": generated_at, "model": "weekly-swing-0094-rank-P", "signals": signals,
        "regime": _compute_regime(P, mem, generated_at),
        "n_positions": len(positions), "cash": round(float(out_paper["cash"]), 2),
        "note": "forward-watch, modeled fills — 0094 weekly swing (0093-N50 signals, CRS-ranked fills; UNDERPOWERED DSR 0.89, not certified)",
    }
    if degenerate:
        # OMITTED when empty, so an envelope from a clean scan is byte-identical to one built without the
        # guard. Present only when the guard actually refused a signal (owner amendment 2026-11-17).
        envelope["degenerate_stops"] = degenerate
    return envelope, sig_hist, analytics, portfolio, hist_df


DEGENERATE_STOPS_FILE = "degenerate_stops.json"   # written every scan: proof the guard ran, plus any refusals
MIN_CACHED_BARS = 300         # a name with fewer cached bars can't warm-up the 44w SMA -> full download
ADJ_JUMP = 0.005              # >0.5% shift on an overlapping close = a corporate action re-adjusted history


# DATA QUARANTINE (prod-fix 2026-11-08). The adjustment guard is right every time, but it raised, and one
# bad name (CONCORDBIO after a 2:1 split, TECHM, TRENT) cost the whole week: scans 10-10, 10-31 and 11-07.
# ON: a name that fails the guards is self-healed by a full re-fetch and, if still bad, quarantined for
# this scan (not held: no new signal; held: kept, frozen, never exited on suspect data). A SYSTEMIC
# failure (> max(5, 2% of the universe) names, or a bad index series) still halts. OFF: the old
# halt-on-first-violation behaviour, byte for byte.
QUARANTINE_NOT_HALT = True
DATA_QUARANTINE_FILE = "data_quarantine.json"


def _quarantine_last_good(tickers, prior_record: dict | None, prev_generated: str | None, as_of) -> dict:
    """{ticker: last-good date} - the boundary after which a quarantined name's data is suspect.

    A name already quarantined in the record this scan found on disk KEEPS its recorded boundary: that
    is the last date the data was good, and re-running the same week (or a second consecutive bad week)
    must not advance it, or the suspect bars published by the first run would read as good. A new name
    gets the last published scan, CLAMPED to the Friday before the data's own week, so a re-run that
    follows a publish of this same week can never put the boundary inside the bad week.
    """
    as_of = pd.Timestamp(as_of)
    clamp = as_of.normalize() - pd.Timedelta(days=int(as_of.weekday())) - pd.Timedelta(days=3)
    persisted = {q["ticker"]: pd.Timestamp(q["last_good"]) for q in (prior_record or {}).get("quarantined", [])
                 if isinstance(q, dict) and q.get("last_good")}
    base = min(pd.Timestamp(prev_generated), clamp) if prev_generated else clamp
    return {t: persisted.get(t, base) for t in tickers}


def _mask_quarantined(P: dict, last_good: dict) -> dict:
    """Make quarantined names unable to produce a NEW signal this scan. Mutates ``P``; returns counts.

    ``last_good`` is {ticker: last-good date}. Clears the live ``last_signal`` and drops every entry window
    dated after that date. Windows on or before it are the record and stay: a held position's entry is
    among them, and the engine freezes that position rather than erasing it.
    """
    n_sig = n_win = 0
    for t in set(last_good) & set(P):
        s = P[t]
        after = pd.Timestamp(last_good[t])
        if s.get("last_signal") is not None:
            s["last_signal"] = None
            n_sig += 1
        for e0 in [e for e in s["entry_win"] if pd.Timestamp(s["dates"][e]) > after]:
            del s["entry_win"][e0]
            n_win += 1
    return {"signals_cleared": n_sig, "entry_windows_dropped": n_win}


def _replace_readjusted(ohlcv: dict, full: dict) -> dict:
    """Swap in a re-adjusted ticker's clean full series WHOLESALE (2026-11-08).

    A split or bonus re-bases the vendor's entire history. The re-fetch used to be MERGED, and
    `merge_ohlcv` keeps every cached date the re-fetch did not cover, so bars older than the re-fetch
    window stayed on the pre-split basis. CONCORDBIO (2-for-1, ex 2026-11-04) came out split-adjusted from
    early 2025 and unadjusted before it; the adjustment guard rightly halted the 2026-11-07 scan on the x2
    step. A ticker whose re-fetch came back empty keeps its old series, and the guard still judges it.
    """
    out = dict(ohlcv)
    for t, df in full.items():
        if df is not None and len(df):
            out[t] = df
    return out


def _quarantine_record_for(qrec: dict | None, do_download: bool) -> dict | None:
    """The quarantine record this scan may act on and publish.

    Online, the data guards in ``_refresh_ohlcv`` fill ``qrec`` and it is returned UNCHANGED - the same object.
    Offline (``--no-download``) the guards never run, so ``qrec`` is still the empty dict it started as: it holds
    no evidence about any name. Treating it as a record crashed the restatement step (``KeyError: 'quarantined'``)
    and, had it not crashed, would have overwritten the published ``data_quarantine.json`` with an empty one.
    Offline therefore carries NO record: nothing is masked, restated or written on the guards' behalf.
    """
    return qrec if do_download else None


def _refresh_ohlcv(start: str, history_days: int, do_download: bool, quarantine_out: dict | None = None,
                   results_dir: Path | None = None) -> dict:
    """Return the LIVE OHLCV cache, refreshed with recent bars unless --no-download.

    PER-TICKER incremental (2026-07-18): names already deep in the cache get a cheap ~25-day top-up;
    only NEW / thin names get the full 44-week warm-up window. This is faster than the old
    all-500-names full pull AND more resilient — a transient yfinance miss on a top-up keeps the
    cached history (the name stays in the week's computation instead of vanishing). The 44-week SMA
    is still recomputed from the FULL cached series each run, so settled history is never re-fetched.

    Requires the OHLCV cache to persist across runs (actions/cache in the workflow); when it doesn't
    (a truly cold checkout) every name is "new" and the behaviour is identical to a full download.

    CORPORATE-ACTION GUARD: a split/bonus re-bases yfinance's whole adjusted history (auto_adjust),
    but a top-up only refreshes recent days — so old cached bars would stay on the pre-split basis, a
    discontinuity that silently poisons the 44-week SMA. We detect it on the overlap (old vs fresh
    close on a shared date) and re-fetch that ticker's full history clean. The monthly cache-key roll
    (workflow) bounds slow dividend-adjustment drift with a periodic clean rebuild.

    DATA QUARANTINE (2026-11-08): pass a dict as ``quarantine_out`` and a name that fails the adjustment
    guards is self-healed (full-depth re-fetch) and, if still bad, QUARANTINED into that dict instead of
    halting the whole scan; only a systemic failure still raises. ``None`` keeps the strict legacy halt.
    """
    ohlcv = load_ohlcv_cache(OHLCV_CACHE) or {}
    # INGEST GUARD (2026-09-14 incident): a closed-market bar already sitting in the cache never feeds the scan.
    from nq.data.trading_calendar import filter_ohlcv_non_session
    ohlcv, _ = filter_ohlcv_non_session(ohlcv, label="weekly cron (cached)")
    if not do_download:
        return ohlcv
    from nq.data.history_guard import assert_open_history_intact, history_starts, open_tickers
    prev_starts = history_starts(ohlcv)      # what each series looked like BEFORE the vendor touched it
    from datetime import date, timedelta
    from nq.data.ohlcv import download_ohlcv, merge_ohlcv, save_ohlcv_cache
    from run_cpcv import build_universe
    # LIVE UNIVERSE (owner 2026-10-13, ADR-0017, config `live_universe_change`): the carried snapshot UNION
    # current PIT members. The snapshot alone had gone ~10% stale and never scanned successors (TMPV, LTM, ...).
    # Membership still gates eligibility, so an ex-member downloaded here cannot signal.
    universe = build_universe("union")
    hist_start = (pd.to_datetime(start) - pd.Timedelta(days=history_days)).date().isoformat()
    today = date.today().isoformat()
    inc_start = (date.today() - timedelta(days=25)).isoformat()   # 25d overlaps a weekly gap comfortably

    cold = [t for t in universe if t not in ohlcv or ohlcv[t] is None or len(ohlcv[t]) < MIN_CACHED_BARS]
    warm = [t for t in universe if t not in cold]
    print(f"OHLCV refresh: {len(cold)} full-history + {len(warm)} incremental (of {len(universe)}) ...", flush=True)
    try:
        if cold:
            ohlcv = merge_ohlcv(ohlcv, download_ohlcv(cold, start=hist_start, end=today)) if ohlcv \
                else download_ohlcv(cold, start=hist_start, end=today)
        if warm:
            # min_bars=1 is load-bearing. download_ohlcv defaults to 50, which is right for a
            # full-history pull and fatal here: a 25-day window is ~18 trading bars, so every warm
            # name was dropped and this merged an EMPTY dict into the cache while reporting success.
            # The book only advanced when the monthly cache key rolled and every name came back
            # cold — which is how a successful 2026-08-10 run published data dated 2026-07-31.
            fresh = download_ohlcv(warm, start=inc_start, end=today, min_bars=1)
            readjusted = _detect_readjusted(ohlcv, fresh)
            ohlcv = merge_ohlcv(ohlcv, fresh)
            if readjusted:
                print(f"corporate-action re-adjust -> clean full re-fetch of {len(readjusted)}: "
                      f"{readjusted[:8]}", flush=True)
                full_start = min([hist_start] + [ohlcv[t].index.min().date().isoformat()
                                                 for t in readjusted if t in ohlcv and len(ohlcv[t])])
                ohlcv = _replace_readjusted(ohlcv, download_ohlcv(readjusted, start=full_start, end=today))
        # INGEST GUARD (2026-09-14 incident): no bar dated on a holiday/weekend (outside declared special
        # sessions) enters the live cache; this also purges one an earlier run already saved.
        from nq.data.trading_calendar import filter_ohlcv_non_session
        ohlcv, _ = filter_ohlcv_non_session(ohlcv, label="weekly cron")
        save_ohlcv_cache(ohlcv, OHLCV_CACHE)
    except Exception as exc:  # noqa: BLE001 — a download hiccup must not lose the existing cache/book
        print(f"download failed ({type(exc).__name__}: {exc}); using cached bars", flush=True)

    # ADJUSTMENT-MONOTONICITY GUARD (2026Q3 foundation audit). `_detect_readjusted` above is a
    # 0.5% threshold on ONE overlapping session ~25 days back; it cannot see a discontinuity deeper
    # in the history than the top-up window, and the audit showed such discontinuities are served by
    # the VENDOR — a fresh single-call download reproduces them, so neither the top-up guard nor the
    # monthly clean rebuild heals them.
    #
    # This runs OUTSIDE the try above on purpose. Inside it, the except would catch the raise and
    # print "download failed ... using cached bars", converting a poisoned cache into a reassuring
    # log line — the precise failure mode the output-contract work was about.
    from nq.data.adjustment_guard import (
        assert_no_live_escalation, assert_no_new_seams, load_book_entry_dates, load_book_positions,
    )
    # Pass the held book so the guard can AUTO-TOLERATE a provably-benign vendor seam (below the
    # dividend scale, outside the 44w window, not held) instead of halting the weekly scan over the
    # recurring upstream re-adjustment. A dangerous seam (large / in-window / held) still halts.
    positions = load_book_positions()
    entry_dates = load_book_entry_dates()
    _qn: set = set()
    if quarantine_out is not None:
        from nq.data.data_quarantine import quarantine_or_halt

        def _refetch_full(tickers: list) -> dict:
            starts = [ohlcv[t].index.min().date().isoformat() for t in tickers if t in ohlcv and len(ohlcv[t])]
            return download_ohlcv(tickers, start=min([hist_start] + starts), end=today)

        ohlcv, qrec = quarantine_or_halt(ohlcv, positions, entry_dates, universe_size=len(universe),
                                         refetch=_refetch_full)
        quarantine_out.update(qrec)
        print(f"data guards: {len(qrec['flagged'])} flagged | {len(qrec['healed'])} self-healed | "
              f"{len(qrec['quarantined'])} QUARANTINED (systemic limit {qrec['systemic_limit']})", flush=True)
        for q in qrec["quarantined"]:
            print(f"::{'error' if q['held'] else 'warning'}::DATA QUARANTINE {q['ticker']} "
                  f"({'HELD - CHECK YOUR STOP AT YOUR BROKER' if q['held'] else 'not held'}): "
                  f"{q['reason']} -> {q['action']}", flush=True)
        if qrec["healed"]:
            print(f"  self-healed by full re-fetch: {qrec['healed']}", flush=True)
            save_ohlcv_cache(ohlcv, OHLCV_CACHE)
        _qn = {q["ticker"] for q in qrec["quarantined"]}
    # A quarantined name is already recorded above; judge the rest so nothing else can slip past.
    _ok = {t: df for t, df in ohlcv.items() if t not in _qn}
    rep = assert_no_new_seams(_ok, positions=positions, entry_dates=entry_dates)
    print(f"adjustment guard: {rep.overall} | symbols {rep.symbols_checked} | "
          f"known seams {len(rep.seams)} | tolerated {len(rep.tolerated_seams)} | "
          f"indeterminate {len(rep.indeterminate)}", flush=True)
    for s in rep.tolerated_seams:
        print(f"  tolerated (benign) {s['symbol']} {s['window_start']}..{s['window_end']} "
              f"x{s['step_factor']:.4f}", flush=True)
    for s in rep.seams:
        print(f"  seam {s['symbol']} {s['window_start']}..{s['window_end']} "
              f"x{s['step_factor']:.4f} ({s.get('provenance', '?')})", flush=True)

    # ESCALATION TRIGGER (ADR-0013, pre-committed 2026-08-06). Decision (b) deferred the live seam
    # repair to the 2026-10-01 review on a stated scope: one suppressed candidate, no open position.
    # This evaluates that scope every run and raises the moment it stops holding.
    ex = assert_no_live_escalation(_ok, positions)
    print(f"  live exposure: {len(ex['in_window'])} seam(s) inside the 44w window "
          f"({[s['symbol'] for s in ex['in_window']]}), "
          f"{len(ex['accepted_live'])} owner-accepted, 0 on open positions", flush=True)

    # HISTORY-TRUNCATION GUARD (2026-10-13). The vendor shortened HEG.NS to start 2026-07-17; with
    # < 44 weekly bars the from-inception rebuild deleted the open HEG trade and reported success. The
    # adjustment guard above looks for price steps and cannot see a series that got shorter. Outside
    # the download try for the same reason as that guard: a raise must halt, not read as a hiccup.
    hg = assert_open_history_intact(prev_starts, ohlcv, open_tickers(Path(results_dir) if results_dir is not None else RESULTS_DIR))   # --state-dir honoured
    print(f"history guard: {len(hg['truncated'])} truncated series | "
          f"{len(hg['open_problems'])} on open trades ({len(hg['acknowledged'])} acknowledged)", flush=True)
    for d in hg["truncated"]:
        print(f"  truncated {d['symbol']}: start {d['was']} -> {d['now']}", flush=True)
    return ohlcv


def _mask_late_entrants(P: dict, late: set, mem: dict | None, effective: str = LIVE_UNIVERSE_EFFECTIVE,
                        today: pd.Timestamp | None = None) -> int:
    """Drop entry windows of names outside the carried snapshot that precede their live entry.

    Pure on its inputs apart from mutating ``P`` in place; returns how many windows were dropped. A
    window's date is its first entry session. The floor per name is the later of ``effective`` and the
    start of the membership period covering today, so a future index entrant cannot reach back either.
    """
    floor0 = pd.Timestamp(effective)
    now = pd.Timestamp(today) if today is not None else pd.Timestamp.today().normalize()
    dropped = 0
    for t in late & set(P):
        floor = floor0
        for d_from, d_to in (mem or {}).get(t.upper(), []):
            if pd.Timestamp(d_from) <= now <= pd.Timestamp(d_to):
                floor = max(floor, pd.Timestamp(d_from))
        s = P[t]
        for e0 in [e for e in s["entry_win"] if pd.Timestamp(s["dates"][e]) < floor]:
            del s["entry_win"][e0]
            dropped += 1
    return dropped


def _detect_readjusted(old: dict, fresh: dict) -> list[str]:
    """Tickers whose overlapping close shifted > ADJ_JUMP between the cache and a fresh top-up — i.e.
    yfinance re-adjusted the whole series for a split/bonus. Those need a clean full re-fetch so the
    44-week SMA isn't computed across mixed adjustment bases. Pure."""
    hits = []
    for t, df in (fresh or {}).items():
        o = (old or {}).get(t)
        if o is None or df is None or len(o) == 0 or len(df) == 0 or "Close" not in o or "Close" not in df:
            continue
        common = o.index.intersection(df.index)
        if len(common) == 0:
            continue
        d0 = common[0]
        try:
            oc, nc = float(o.loc[d0, "Close"]), float(df.loc[d0, "Close"])
        except Exception:  # noqa: BLE001
            continue
        if oc > 0 and abs(nc / oc - 1.0) > ADJ_JUMP:
            hits.append(t)
    return hits


def _refresh_nifty50(do_download: bool) -> None:
    """Refresh the pinned Nifty-50 CSV (the CRS denominator) with recent bars. Non-fatal — a fetch
    hiccup falls back to the committed series so the book still runs."""
    if not do_download:
        return
    from datetime import date
    try:
        import yfinance as yf
        csv = CRS.NIFTY50_CSV
        existing = pd.read_csv(csv, parse_dates=["date"]) if Path(csv).exists() else pd.DataFrame(columns=["date", "nifty50_close"])
        d = yf.download("^NSEI", start="2015-01-01", end=date.today().isoformat(), progress=False, auto_adjust=False)
        close = d["Close"]; close = close.iloc[:, 0] if hasattr(close, "columns") else close
        fresh = pd.DataFrame({"date": pd.to_datetime(close.index).tz_localize(None),
                              "nifty50_close": close.values}).dropna()
        merged = pd.concat([existing, fresh]).drop_duplicates("date", keep="last").sort_values("date")
        merged.to_csv(csv, index=False)
        print(f"nifty-50 refreshed -> {merged['date'].max().date()} ({len(merged)} rows)", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"nifty-50 refresh failed ({type(exc).__name__}: {exc}); using committed CSV", flush=True)


class StaleDataError(RuntimeError):
    """The panel did not advance though sessions have elapsed — the cache is frozen."""


def _previous_generated_at(state_dir: Path) -> str | None:
    """The `generated_at` of the last published envelope, or None on a cold checkout."""
    p = Path(state_dir) / "signals_today_weekly.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("generated_at")
    except Exception:                                   # noqa: BLE001 — absence is not an error
        return None


def _sessions_after(day: str, upto: str) -> int:
    """NSE sessions strictly after ``day`` and up to ``upto``. Weekend- and holiday-aware."""
    # REGULAR sessions via the one trading calendar (a Muhurat/Budget special session is not a session the
    # panel is obliged to have advanced past; an unlisted-past-coverage holiday degrades with a warning).
    from nq.data.trading_calendar import sessions_between
    return len(sessions_between(day, upto, regular=True))


def _assert_data_advanced(prev: str | None, now_: str, *, allow_stale: bool = False) -> None:
    """Raise when the panel did NOT advance although at least one session has elapsed.

    This is the control that was missing. Every existing check verified that a STEP RAN — the
    adjustment guard, the output contract, the scheduler-health card, the commit itself — and all of
    them were green on 2026-08-10 while the panel republished 2026-07-31 for the ninth day running.
    A control that asserts a job ran cannot see a job that ran on unchanged input.

    Deliberately fatal rather than a warning. The prior design reasoned that "a download hiccup must
    not lose the existing cache/book", which is right, but it conflated LOSING the cache with
    PUBLISHING STALE DATA AS FRESH. Refusing to publish keeps the cache and costs one re-run;
    publishing silently poisons the forward record's freshness and is not detectable downstream.

    Same-day re-runs are legitimate and do not raise: no session has elapsed, so there is nothing to
    advance to. ``--allow-stale`` exists for a deliberate offline replay.
    """
    if prev is None or allow_stale or now_ > prev:
        return
    from nq.data.trading_calendar import today_ist
    elapsed = _sessions_after(prev, str(today_ist()))
    if elapsed <= 0:
        return
    raise StaleDataError(
        f"PANEL DID NOT ADVANCE. Last published data date {prev}; this run also produced {now_}, "
        f"but {elapsed} NSE session(s) have closed since {prev}.\n"
        "The OHLCV cache is not being refreshed. Do NOT publish this book: the artifacts would be "
        "byte-plausible and nine days old, exactly as on 2026-08-10.\n"
        "First suspect the incremental top-up (nq.data.ohlcv.download_ohlcv drops names under "
        "`min_bars`; the cron's 25-day window is ~18 sessions and must pass min_bars=1).\n"
        "Re-run once the source is serving. --allow-stale forces a deliberate offline replay.")


def _base_swing_record(out: dict, ledger: list, inception: str, generated_at: str) -> dict:
    """The forward record of the base-swing WATCHED arm — `prereg_swing.md §4`'s comparator.

    §4 decides on forward **MaxDD** and **Calmar**, both read off the NAV curve, so the curve is
    written out in full rather than only its summary: at the review the two books must be compared
    over a *common* window, and only the curve supports that. Closed-trade count is carried because
    §4's floor is >=20 per book.

    Not surfaced anywhere. This book contains Grade-B names, which the owner rule forbids showing.
    """
    curve = out["curve"]
    dd, cagr = float(out["dd"]), float(out["cagr"])
    return {
        "book": "base-swing",
        "rule": "all grades, fund strongest-first, ₹10L cash gate (forward/prereg_swing.md §2)",
        "status": "WATCHED — logged, never traded, never surfaced (contains Grade-B names)",
        "authority": "forward/prereg_swing.md §4 (A-only vs base-swing, decided 2027-07-01)",
        "inception": inception,
        "as_of": generated_at,
        "n_closed": int(out["trades"]),
        "sharpe": None if pd.isna(out["sharpe"]) else round(float(out["sharpe"]), 4),
        "cagr_pct": round(cagr * 100.0, 3),
        "maxdd_pct": round(dd * 100.0, 3),
        "calmar": round(cagr / abs(dd), 4) if dd else None,
        "win_rate_pct": None if pd.isna(out["wr"]) else round(float(out["wr"]) * 100.0, 2),
        "expectancy_R_gross": None if pd.isna(out["expR"]) else round(float(out["expR"]), 4),
        "exit_reasons": out["reasons"],
        "nav": [{"date": str(d)[:10], "equity": round(float(v), 2)} for d, v in curve.items()],
        "_units": ("cagr/maxdd/calmar/sharpe are NET of costs, off the NAV curve. expectancy_R is "
                   "GROSS — R is computed on raw prices (run_bhanushali_weekly_rank), so it is NOT "
                   "comparable to the net NAV metrics. §4 decides on MaxDD and Calmar only."),
        "_why": ("§2 registered this arm as reconstructable from the uncapped signal ledger, but "
                 "that ledger is filtered to Grade A, so the arm never accrued. Logging started "
                 "2026-08-08; anything before that date is absent by design — §3 forbids "
                 "backfilling reconstructed history into the forward record."),
    }


# SHADOW EXIT (2026-11-03, diagnostics/research/explore/2026-11-03_giveback_solution_map.md). The live book
# runs LIVE_EXIT; this rule is run beside it, never traded and never shown on a card, so the review can judge
# it on forward trades. Only entries on or after SHADOW_EXIT_EFFECTIVE count as forward evidence: earlier
# trades are reconstructed history (the rule was chosen after seeing them) and are labelled as such.
SHADOW_EXIT_RULE = {"lockin_mfe": 1.0, "lockin_at": 0.0}     # stop to entry once the peak reaches +1R
SHADOW_EXIT_EFFECTIVE = "2026-11-09"                       # first entry week after the rule was fixed


def _shadow_exit_kwargs() -> dict:
    return {**LIVE_EXIT, "scaled_exit": {**LIVE_EXIT["scaled_exit"], **SHADOW_EXIT_RULE}}


def _trade_r(P: dict, out: dict, ledger: list) -> dict:
    """(ticker, entry_date) -> {R, status}: closed trades at their booked R, open ones marked at the last close
    (banked tranches plus the remaining fraction at the mark, in units of initial risk)."""
    rows = {}
    for r in ledger:
        rows[(r["tkr"], str(r["entry_date"])[:10])] = {"R": round(float(r["R"]), 3), "status": "closed",
                                                       "exit_reason": str(r["reason"])}
    for t, p in out["open_positions"].items():
        if "rec" not in p or not p.get("risk0"):
            continue
        cur = float(_last(P, t, "c"))
        mark = p.get("realized_r", 0.0) + p.get("frac_left", 1.0) * (cur - float(p["en"])) / float(p["risk0"])
        rows[(t, str(p["rec"]["entry_date"])[:10])] = {"R": round(float(mark), 3), "status": "open"}
    return rows


def _shadow_exit_record(P: dict, live: tuple, shadow: tuple, live_paper: dict, shadow_paper: dict,
                        generated_at: str) -> dict:
    """Live vs shadow exit, per trade (uncapped tracker) and for the ₹10L book (NAV, MaxDD)."""
    a, b = _trade_r(P, *live), _trade_r(P, *shadow)
    trades = []
    for k in sorted(set(a) | set(b), key=lambda k: (k[1], k[0])):
        trades.append({"ticker": k[0], "entry_date": k[1],
                       "forward": k[1] >= SHADOW_EXIT_EFFECTIVE,
                       "live": a.get(k), "shadow": b.get(k)})

    def _sum(fwd: bool) -> dict:
        both = [t for t in trades if t["forward"] == fwd and t["live"] and t["shadow"]]
        lr = sum(t["live"]["R"] for t in both); sr = sum(t["shadow"]["R"] for t in both)
        return {"n_trades": len(both), "live_sum_R": round(lr, 2), "shadow_sum_R": round(sr, 2),
                "shadow_minus_live_R": round(sr - lr, 2)}

    def _book(out: dict) -> dict:
        c = pd.Series(out["curve"], dtype=float)
        return {"equity": round(float(c.iloc[-1]), 2) if len(c) else None,
                "maxdd_pct": round(float((c / c.cummax() - 1).min() * 100), 3) if len(c) else None}

    return {
        "rule": "stop moves to entry once the trade's peak reaches +1R (scaled_exit lockin_mfe=1.0, lockin_at=0.0)",
        "status": "SHADOW — computed beside the live book, never traded, never shown on a card",
        "authority": "diagnostics/research/explore/2026-11-03_giveback_solution_map.md; decided at a review, not here",
        "effective": SHADOW_EXIT_EFFECTIVE,
        "as_of": generated_at,
        "forward": _sum(True),
        "reconstructed_before_effective": _sum(False),
        "paper_book": {"live": _book(live_paper), "shadow": _book(shadow_paper)},
        "trades": trades,
        "_why": ("Only trades entered on or after `effective` are forward evidence. Earlier ones are listed for "
                 "context but the rule was chosen after seeing them. Open trades are marked at the last close."),
    }


def _write_brain_logs(plog: list, elog: list, generated_at: str, sd: Path) -> None:
    """Persist what the capital book HELD each session, and what was DONE to it.

    The engine gained `position_log` (881a5ec) and `event_log` (c361272) and NOTHING PASSED EITHER, so
    both were capability with no data: the hooks existed, the weekly scan never used them, and every
    Saturday that passed was a week of holdings and management history permanently lost. That is the
    same argument that put the SMA panel's accumulation ahead of the review, and it applies harder here
    — a weekly position snapshot cannot be differentiated back into events, because by the next Saturday
    the fraction and the fill price are gone.

    Both are DETERMINISTIC FULL REBUILDS, not append-only logs: the cron recomputes the book from
    inception every run, so the correct shape is a file that is rewritten and must be byte-reproducible,
    like `curve` and the attribution ledger. A hash chain would be wrong here — chains are for things
    that cannot be re-derived.

    Written even when EMPTY, with the header, so "no events this week" is visible as a fact rather than
    inferred from a missing file.
    """
    out = sd / "brain"
    out.mkdir(parents=True, exist_ok=True)

    pos = pd.DataFrame(plog, columns=["date", "tkr", "shares", "mark_px", "notional", "marked_absent",
                                      "entry", "stop", "risk0", "cash", "equity"])
    if len(pos):
        pos.insert(0, "as_of", generated_at)
    pos.to_csv(out / "position_log.csv.gz", index=False, compression="gzip")

    ev_path = out / "management_events.jsonl"
    with open(ev_path, "w", encoding="utf-8", newline="\n") as fh:
        for row in elog:
            fh.write(json.dumps({"as_of": generated_at, **row}, sort_keys=True, default=str) + "\n")

    kinds: dict[str, int] = {}
    for row in elog:
        kinds[row.get("event_type", "?")] = kinds.get(row.get("event_type", "?"), 0) + 1
    print(f"brain logs: {len(pos)} position-day rows, {len(elog)} management event(s) "
          f"({', '.join(f'{k}={v}' for k, v in sorted(kinds.items())) or 'none'}) -> {out}", flush=True)


def _write_sma_panel(P: dict, a_set, generated_at: str, sd: Path) -> None:
    """Per-stock 44-week-SMA AUDIT PANEL for the latest completed week (transparency, not an input).

    One row per universe name: the exact 44w SMA the cards use (`_sma44_now`), the week's OHLC, and the
    setup gates evaluated on the SAME numbers, so the owner (or an inner-circle reviewer) can verify why
    ANY name is or isn't a setup without re-running the engine. It is NEVER read back by the cron; the
    engine always recomputes from raw OHLCV. The line is a 44-week SMA (never EMA) — see the R94 engine
    + docs/decisions/0010.

    TWO DESTINATIONS since 2026-09-27, and the second one is the point:

      * `results/weekly_sma_panel.csv` — the flat latest-week snapshot, OVERWRITTEN weekly. The
        dashboard and the output contract read this, so it keeps its name and its behaviour.
      * `results/sma_panel/<as_of>.csv` — the same rows under a dated name, APPEND-ONLY.

    Why the second exists. The panel is the only artifact that records the names that did NOT fire — the
    rejection and near-miss population, and the one counterfactual set the programme cannot reconstruct
    after the fact, because it depends on the 44w SMA and the CRS ranking as they stood in that week on
    that price vintage. Overwriting it weekly meant that population never accumulated: the file held one
    `as_of` and 494 rows, and every week that passed was a week of it permanently lost. A dated write
    costs one file a week and cannot be done retroactively.
    """
    # grade_a_entries returns (ticker, entry_day_idx) tuples, so a name is Grade-A NOW iff its LATEST
    # entry window is in the top-N set. Reduce to bare tickers keyed on that latest window.
    a_set = a_set or set()
    a_tickers = {t for (t, s) in P.items()
                 if (s.get("entry_win") and (t, max(s["entry_win"])) in a_set)}
    rows = []
    for t, s in P.items():
        wk = s.get("wk_hlc") or {}
        if not wk:
            continue
        j = max(wk)                                            # latest week's weekend day-index
        hi, lo, cl = wk[j][0], wk[j][1], wk[j][2]
        sma = _sma44_now(P, t)
        smaok = sma == sma                                    # not NaN
        fired = s.get("last_signal") is not None
        rows.append({
            "ticker": t,
            "week_ending": str(pd.Timestamp(s["dates"][j]).date()),
            "weekly_close": round(float(cl), 2),
            "weekly_low": round(float(lo), 2),
            "weekly_high": round(float(hi), 2),
            "sma44": round(float(sma), 2) if smaok else None,
            "close_above_sma": bool(smaok and cl > sma),
            "touch_ok": bool(smaok and lo <= sma * 1.07),     # low within 7% above (or below) the SMA
            "dist_to_sma_pct": round((cl / sma - 1) * 100, 2) if smaok and sma else None,
            "is_signal": bool(fired),
            # Grade-A = fired THIS completed week AND top-5 by CRS that week. is_signal & !is_grade_a = a
            # Grade-B fire (not traded). A name whose last fire was weeks ago is not currently actionable.
            "is_grade_a": bool(fired and t in a_tickers),
            "crs_rank_dist": round(float(s["last_signal"]["rank"]), 4) if fired else None,
        })
    if not rows:
        return
    df = pd.DataFrame(rows).sort_values(["is_grade_a", "is_signal", "ticker"], ascending=[False, False, True])
    df.insert(0, "as_of", generated_at)
    df.to_csv(sd / "weekly_sma_panel.csv", index=False)
    # The dated copy is append-only: a re-run of the SAME as_of legitimately restates that week (the
    # price vintage may have been corrected), but it can never remove an earlier week.
    dated_dir = sd / "sma_panel"
    dated_dir.mkdir(parents=True, exist_ok=True)
    dated = dated_dir / f"{generated_at}.csv"
    df.to_csv(dated, index=False)
    weeks = len(list(dated_dir.glob("*.csv")))
    print(f"sma panel: {len(df)} names | {int(df['is_signal'].sum())} signals | "
          f"{int(df['is_grade_a'].sum())} grade-A -> {sd / 'weekly_sma_panel.csv'} "
          f"+ {dated} ({weeks} week(s) accumulated)", flush=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="weekly-swing (0093 + Nifty-50 CRS) forward-watch paper runner")
    ap.add_argument("--start", default=INCEPTION_DEFAULT, help="inception (clean forward start) YYYY-MM-DD")
    ap.add_argument("--state-dir", default=str(RESULTS_DIR))
    ap.add_argument("--no-download", action="store_true", help="use the cache as-is (test/offline)")
    ap.add_argument("--history-days", type=int, default=520, help="calendar days of history before inception for the 44-week-SMA warmup")
    ap.add_argument("--capture-axes-only", action="store_true",
                    help="refresh data, log the live signals' quality axes to the write-once capture "
                         "log, and exit (no engine run, nothing else written) - for a daily/retry job")
    ap.add_argument("--allow-stale", action="store_true",
                    help="publish even if the panel did not advance (deliberate offline replay)")
    args = ap.parse_args(argv)
    sd = Path(args.state_dir); sd.mkdir(parents=True, exist_ok=True)

    # LIVE data = data/ohlcv.pkl (self-refreshed here). NOT corrected_universe(): the backfill/alias
    # delisted names are a backtest-only survivorship tool, are not committed to the repo (would crash
    # the cron), and a forward book only ever trades currently-listed names. Empty -> valid empty book.
    qrec: dict | None = {} if QUARANTINE_NOT_HALT else None
    ohlcv = _refresh_ohlcv(args.start, args.history_days, not args.no_download, quarantine_out=qrec, results_dir=sd)
    qrec = _quarantine_record_for(qrec, not args.no_download)   # offline: the guards did not run
    _refresh_nifty50(not args.no_download)               # CRS denominator (finding 0037)
    if QUARANTINE_NOT_HALT and not args.no_download:
        # The index is the denominator of EVERY name's CRS rank: a bad index series is systemic, never a
        # per-name quarantine. Only checked on a live refresh (offline replays use the committed CSV).
        from nq.data.data_quarantine import check_index_series
        _ends = [df.index.max() for df in ohlcv.values() if df is not None and len(df)]
        check_index_series(CRS.NIFTY50_CSV, as_of=max(_ends) if _ends else None)
    mem = load_membership()
    # LIVE strategy = 0093 + Nifty-50 with CRS-ranked fills (finding 0038; supersedes arbitrary fill).
    P = R94.prep_weekly_rank(ohlcv, **LIVE_PREP)
    from run_cpcv import build_universe
    _late = set(build_universe("union")) - set(build_universe("current"))
    print(f"late entrants: {_mask_late_entrants(P, _late, mem)} past entry window(s) masked "
          f"across {len(_late & set(P))} name(s) outside the snapshot", flush=True)
    # The panel's own latest session, pinned for every one-ticker demerger view, so a view cannot
    # disagree with the panel about which week is still open.
    prep_kw = dict(LIVE_PREP, as_of=max((pd.Timestamp(s["dates"][-1]) for s in P.values()), default=None))
    # Grade-A only: trade the TOP-5-by-CRS signals of each week. Owner rule — never surface or buy
    # Grade B; there are always enough strong A names.
    # DATA QUARANTINE: a name the guards set aside cannot signal this scan; a held one is frozen below.
    # `after` is the last scan that published (the last good data); without one, a week before the data.
    q_freeze: dict = {}
    try:
        _prior = json.loads((sd / DATA_QUARANTINE_FILE).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - no record yet (or unreadable) -> the clamp alone decides
        _prior = None
    if qrec and qrec.get("quarantined"):
        q_freeze = _quarantine_last_good([q["ticker"] for q in qrec["quarantined"]], _prior,
                                         _previous_generated_at(sd), qrec["as_of"])
        for q in qrec["quarantined"]:
            q["last_good"] = str(q_freeze[q["ticker"]].date())     # persisted: a re-run must not advance it
        _lg = {t: str(d.date()) for t, d in sorted(q_freeze.items())}
        print(f"data quarantine: {_mask_quarantined(P, q_freeze)} last-good {_lg}", flush=True)
    _gen = max((pd.Timestamp(x["dates"][-1]) for x in P.values()), default=None)
    if _gen is not None:                                  # at-signal axes, before anything can halt the run
        _new = capture_signal_axes(P, mem, str(_gen.date()),
                                   "capture_only" if args.capture_axes_only else "weekly_scan",
                                   path=sd / "signal_axes_capture.jsonl")
        print(f"signal-axes capture: {len(_new)} new signal(s) logged", flush=True)
    if args.capture_axes_only:
        return 0
    a_set = R94.grade_a_entries(P)
    # B′ (LIVE CORPORATE ACTIONS above): the same events reach all three books, so the paper book, the
    # signal ledger and the watched arm cannot disagree about a demerged holding. A registered ratio the
    # prices contradict raises DemergerCliffMismatch and the run publishes nothing — fail closed.
    ca_events = R94.build_demerger_events(ohlcv, load_demerger_rows(), **prep_kw)
    ca_hold = dict(LIVE_CA_HOLD, ca_reviewed=load_ca_reviews() | genuine_move_releases(ohlcv, args.start, sd))
    if q_freeze:
        ca_hold["quarantine"] = q_freeze       # engine: freeze positions in these names after last-good
    # LIVE PRE-TRADE REFUSALS (owner 2026-12-02): rides with the hold kwargs so every book sees the same refusals.
    pretrade = live_pretrade_refusal(sd, P, not args.no_download)
    if pretrade is not None:
        ca_hold["pretrade_refusal"] = pretrade
    # ── ₹10L paper book — realistic capital sim (A-only), kept for the NAV/equity portfolio.
    led_paper: list = []
    # The CAPITAL book is the one whose holdings and management events are worth recording: it is the
    # book that would hold real positions (0146). Both logs are OBSERVATION ONLY — the engine appends to
    # these lists and never reads them back — and both are rebuilt from inception every run, exactly like
    # the curve, so they are deterministic rather than append-only.
    plog: list = []
    elog: list = []
    out_paper = R94.backtest(P, mem, ledger=led_paper, start=args.start, return_state=True, a_grade=a_set,
                             **LIVE_DISCIPLINE, **LIVE_EXIT, **LIVE_STALENESS, **LIVE_FILL_GUARD, demerger_events=ca_events,
                             **ca_hold, position_log=plog, event_log=elog)
    # ── UNCAPPED signal ledger — every A signal tracked (cash never runs out), so a name is followed
    #    week to week regardless of what ₹10L could afford. This drives the SIGNALS page.
    led_all: list = []
    # Owner 2026-11-29: the call record's tranches (every partial book, the exact fill and exit, stop0, sh0) for
    # results/call_tranches.json. OBSERVATION ONLY — appended to a list the engine never reads back.
    elog_all: list = []
    out_all = R94.backtest(P, mem, ledger=led_all, start=args.start, return_state=True, uncapped=True,
                           a_grade=a_set, **LIVE_DISCIPLINE, **LIVE_EXIT, **LIVE_STALENESS, **LIVE_FILL_GUARD,
                           demerger_events=ca_events, **ca_hold, event_log=elog_all, log_fills=True)
    # ── base-swing WATCHED arm (forward/prereg_swing.md §2) — ALL grades (no a_grade filter), same
    #    ₹10L cash gate and the same LIVE_* discipline as the traded book. Logged, NEVER traded and
    #    NEVER surfaced: the owner rule above forbids showing Grade B, so this result is deliberately
    #    not passed to build_envelopes, the cards, the signals page or the memos.
    #
    #    Why it exists. §2 registers base-swing as "reconstructable from the uncapped signal ledger
    #    (every signal, all grades)" — but BOTH books above are filtered by `a_grade=a_set`, so no
    #    all-grade record was ever written and the arm has never accrued. §4 decides A-only vs
    #    base-swing at the 2027-07-01 review and needs >=20 forward closed trades PER BOOK; its
    #    insufficient-evidence clause defaults to base-swing. With no comparator accruing, that
    #    default fires mechanically at every review and retires the live product without evidence.
    #    This cannot be repaired later: §3 forbids reconstructed history entering the forward record,
    #    so every week unlogged is a week of the comparison permanently lost.
    led_base: list = []
    out_base = R94.backtest(P, mem, ledger=led_base, start=args.start, return_state=True,
                            **LIVE_DISCIPLINE, **LIVE_EXIT, **LIVE_STALENESS, **LIVE_FILL_GUARD, demerger_events=ca_events,
                            **ca_hold)
    # data's last date = the "as of" the book is current to
    last = max((pd.Timestamp(s["dates"][-1]) for s in P.values()), default=pd.Timestamp(args.start))
    generated_at = str(last.date())
    _assert_data_advanced(_previous_generated_at(sd), generated_at, allow_stale=args.allow_stale)

    envelope, sig_hist, analytics, portfolio, hist_df = build_envelopes(
        P, out_all, led_all, out_paper, generated_at, mem,
        pretrade_record=(pretrade.rec if pretrade is not None else None))

    if qrec is not None:
        # HEALED RESTATEMENTS (owner decision 2026-11-13): a name quarantined last scan that is clean now may
        # rebuild its closed history differently. That is listed for the owner to approve, never declared here.
        from nq.data.data_quarantine import RESTATEMENTS_FILE, pending_restatements, write_quarantine_record
        try:
            _prev_hist = json.loads((sd / "signals_history_weekly.json").read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _prev_hist = []
        try:
            _declared = json.loads((sd / RESTATEMENTS_FILE).read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _declared = {}
        try:
            from check_history_drift import is_rebase as _is_rebase
        except Exception:  # noqa: BLE001
            _is_rebase = None
        _healed_now = ({q["ticker"] for q in (_prior or {}).get("quarantined", []) if isinstance(q, dict)}
                       - {q["ticker"] for q in qrec["quarantined"]})
        qrec["pending_restatements"] = pending_restatements(
            _prev_hist, json.loads(json.dumps(sig_hist, default=str)), _healed_now, _declared,
            carried=(_prior or {}).get("pending_restatements"), is_rebase=_is_rebase)
        for _r in qrec["pending_restatements"]:
            print(f"::error::HEALED DATA would RESTATE a closed trade - needs OWNER APPROVAL: {_r['trade']} "
                  f"({_r['kind']}). {_r['approve']}", flush=True)
        write_quarantine_record(sd / DATA_QUARANTINE_FILE, dict(qrec, as_of=generated_at))
    # the specific guard reason, on the card and on the paper-book row
    for _c in list(envelope["signals"]) + [dict(v, ticker=k) for k, v in portfolio["positions"].items()]:
        if isinstance(_c, dict) and isinstance(_c.get("data_quarantine"), dict):
            _q = next((q for q in (qrec or {}).get("quarantined", []) if q["ticker"] == _c.get("ticker")), None)
            if _q:
                _c["data_quarantine"]["reason"] = _q["reason"]
    # Degenerate-stop guard: the record is written EVERY scan, refusals or none (owner request 2026-11-17), so
    # the health report can say "ran, N refused" and the absence of the file means the guard did not run rather
    # than that it found nothing. The published card payloads are untouched either way: an empty list only ever
    # lands in this record, never in the envelope.
    _degen = sd / DEGENERATE_STOPS_FILE
    _refused = envelope.get("degenerate_stops") or []
    _degen.write_text(json.dumps({"as_of": generated_at, "threshold_pct": MIN_STOP_DISTANCE * 100,
                                  "ran": True, "n_candidates": len(envelope["signals"]) + len(_refused),
                                  "n_refused": len(_refused), "refused": _refused}, indent=2, default=str),
                      encoding="utf-8")
    print(f"degenerate-stop guard: ran, {len(_refused)} refused "
          f"(threshold {MIN_STOP_DISTANCE * 100:g}% of entry)", flush=True)
    if _refused:
        for _d in envelope["degenerate_stops"]:
            print(f"::error::DEGENERATE STOP (data error, signal refused): {_d['ticker']} {_d['signal_date']} "
                  f"entry {_d['entry']} stop {_d['stop']} ({_d['stop_distance_pct']}% apart)", flush=True)
    (sd / "signals_today_weekly.json").write_text(json.dumps(envelope, indent=2, default=str), encoding="utf-8")
    (sd / "signals_history_weekly.json").write_text(json.dumps(sig_hist, indent=2, default=str), encoding="utf-8")
    write_stop_record(sd / STOP_RECORD_FILE, lambda: stop_record_rows(P, out_all, led_all, generated_at))
    write_paper_trades(sd, led_paper, generated_at)            # first: the issued-calls record joins it
    write_call_tranches(sd, led_all, elog_all, out_all.get("open_positions") or {}, P, generated_at)
    update_midcap150_tri()                                      # the record's benchmark, before it is read
    refresh_dividends(sd, envelope, generated_at)              # total return per call, before it is read
    write_pretrade_refusals(sd, pretrade, generated_at)
    write_issued_calls(sd, envelope, sig_hist, generated_at, P, plog)
    (sd / "signal_analytics_weekly.json").write_text(json.dumps(analytics, indent=2, default=str), encoding="utf-8")
    (sd / "paper_portfolio_weekly.json").write_text(json.dumps(portfolio, indent=2, default=str), encoding="utf-8")
    hist_df.to_csv(sd / "portfolio_history_weekly.csv", index=False)
    run_ca_engine_pass(sd, ohlcv, envelope, portfolio, generated_at)
    run_ca_confirm_shadow(sd, ohlcv, portfolio, generated_at)
    (sd / "base_swing_forward.json").write_text(
        json.dumps(_base_swing_record(out_base, led_base, args.start, generated_at),
                   indent=2, default=str), encoding="utf-8")
    # SHADOW EXIT — the same two books under the shadow rule; written to its own file, never to a card.
    led_sh_all: list = []
    out_sh_all = R94.backtest(P, mem, ledger=led_sh_all, start=args.start, return_state=True, uncapped=True,
                              a_grade=a_set, **LIVE_DISCIPLINE, **_shadow_exit_kwargs(), **LIVE_STALENESS, **LIVE_FILL_GUARD,
                              demerger_events=ca_events, **ca_hold)
    out_sh_paper = R94.backtest(P, mem, ledger=[], start=args.start, return_state=True, a_grade=a_set,
                                **LIVE_DISCIPLINE, **_shadow_exit_kwargs(), **LIVE_STALENESS, **LIVE_FILL_GUARD,
                                demerger_events=ca_events, **ca_hold)
    (sd / "shadow_exit_forward.json").write_text(
        json.dumps(_shadow_exit_record(P, (out_all, led_all), (out_sh_all, led_sh_all), out_paper, out_sh_paper,
                                       generated_at), indent=2, default=str), encoding="utf-8")
    _write_sma_panel(P, a_set, generated_at, sd)
    _write_brain_logs(plog, elog, generated_at, sd)

    # DECISION MEMOS (operating layer, forward_plan Tier-3): one auditable setup/strength/risk/plan/status
    # memo per signal with an APPROVED/WATCHLIST/REJECTED stamp, so the owner's manual call is logged against
    # a fixed rubric (fights the measured execution-decay). Reporting only — does NOT touch the engine/book.
    from gen_decision_memo import build_memo, render_md  # noqa: E402
    _rg = envelope.get("regime")
    _ctx = {"regime": _rg.get("status") if isinstance(_rg, dict) else _rg}
    _memos = [build_memo(s, _ctx) for s in envelope["signals"] if isinstance(s, dict) and "entry" in s]
    (sd / "decision_memos_weekly.json").write_text(json.dumps(_memos, indent=2, default=str), encoding="utf-8")
    (sd / "decision_memos_weekly.md").write_text(
        f"# Weekly Decision Memos — {generated_at} | regime {_ctx['regime']} | {len(_memos)} signals\n\n"
        + "\n".join(render_md(m) for m in _memos), encoding="utf-8")

    # A frozen holding must be LOUD in the Actions log, not only on a card someone may not open.
    for _book, _out in (("paper", out_paper), ("uncapped", out_all), ("base-swing", out_base)):
        for _t, _p in _out["open_positions"].items():
            if _p.get("ca_hold"):
                _h = _p["ca_hold"]
                print(f"::warning::CORPORATE-ACTION HOLD [{_book}] {_t} {_h['date']}: {_h['leg']} "
                      f"{_h['move_pct']}% ({_h['prior_close']} -> {_h['price']}) — register the event in "
                      f"{CORPORATE_ACTIONS_ADDENDUM.name} or record GENUINE_MOVE in "
                      f"{CORPORATE_ACTION_REVIEWS.name}", flush=True)
    print(f"weekly cron: inception {args.start} | as-of {generated_at} | "
          f"{sum(1 for s in envelope['signals'] if s.get('tier') == 'signal' and not s.get('bought_date')):>3} open | "
          f"tracked-held {len(out_all['open_positions']):>3} | completed {analytics['total_closed']:>3} | "
          f"paper NAV {portfolio['total_value']:,.0f} -> {sd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
