"""Pre-reg 0094 — CRS-strength fill ranking on the live weekly book (Level-0, no training).

Signal set is byte-identical to the LIVE 0093 + Nifty-50 config (finding 0037). The ONE change: when
multiple signals compete for limited cash, fillable candidates are attempted in DESCENDING CRS distance
(rank = RS / SMA40(RS) − 1 at the signal week; RS = weekly close / Nifty-50) instead of arbitrary dict
order. Nothing is added to or dropped from the signal set — only who gets the cash first.

Pre-declared diagnostic: rank-IC (Spearman of rank vs realized trade R) — decides whether any trained
(Level-2) ranker is ever worth building.

Frozen in diagnostics/research/preregistry/0094-weekly-crs-rank-fill.md.

    python scripts/run_bhanushali_weekly_rank.py [--ledger]
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import run_bhanushali_weekly_crs as CRS  # noqa: E402
import run_bhanushali_weekly_full as W89  # noqa: E402
from nq.data.membership import load_membership, ticker_in_index_on  # noqa: E402
from nq.engine.portfolio import vol_target_scalar  # noqa: E402  — O-009 de-gross scalar (shared formula, pre-reg 0095)
from nq.runner.research import _dsr_from_bootstrap  # noqa: E402
from nq.validation.bootstrap import DEFAULT_BLOCK, block_bootstrap_metric  # noqa: E402
from nq.validation.dsr import cumulative_n_trials, lifetime_n_trials  # noqa: E402
from nq.validation.metrics import sharpe as sharpe_fn  # noqa: E402
from run_bhanushali_faithful import EQ0, START  # noqa: E402
from run_bhanushali_path1 import corrected_universe  # noqa: E402
from run_bhanushali_sixstep import RISK, STT_PCT, _cost_leg, _row, _slices, prep  # noqa: E402
from run_bhanushali_sixstep_runner import TRAIL_PCT  # noqa: E402
from run_bhanushali_weekly_full import CAP_WEEKS  # noqa: E402

# The trial count the certification of record was deflated at (forward/prereg_swing.md §0 and §1:
# Sharpe 1.132 / DSR 0.894 @ n_trials 114). PINNED, never read from the live counter — see the
# comment at the DSR block below. Changing this re-bases the certification and is a governance act,
# not an edit. `tests/test_swing_certification_provenance.py` holds it to the pre-registration.
CERTIFIED_N_TRIALS = 114
SLOPE_MIN, SLOPE_LOOKBACK, TOUCH_BAND, CRS_LEN = 0.03, 13, 0.07, 40   # the live 0093-N50 params (frozen)


# ── COMPLETED WEEKS ONLY (prod-fix 2026-09-15) ──────────────────────────────────────────────────────
# The engine groups bars by ISO week and treats each group's LAST bar as that week's close. For every
# week in history that is right. For the week the data is still inside it is not: a run on Tuesday
# makes Tuesday's close the "weekly close", and every weekly exit rule (hard stop, pattern tranche,
# runner SMA break) fires on it. The 2026-09-15 manual scan queued SIX false stop exits that way —
# ASTERDM closed 741.25 against a 745.05 stop on a Tuesday — and published them as "SELL at Monday's
# open". Signals already refused a partial week (fault F7, `last_signal` below); exits never did.
#
# A week is closed when no NSE session remains in it. Friday (or a Saturday special session) closes it;
# so does a Thursday — or earlier — when every remaining weekday is an exchange holiday. That HOLIDAY
# GUARD matters: a plain weekday rule would read a Friday-holiday week as partial, and a stop the
# Thursday close breached would not be acted on until the following week.
#
# Past the calendar's coverage (NSE publishes one year at a time — config.NSE_HOLIDAYS_COVERED_*) the
# holidays cannot be known, so only Friday/Saturday closes a week: a known late exit beats a guess that
# acts on a partial bar. The cron's weekly run lands on Saturday, where the question never arises.
def week_closed_at(d) -> bool:
    """True when no NSE trading session remains in `d`'s ISO week after `d`."""
    from config import NSE_HOLIDAYS, NSE_HOLIDAYS_COVERED_FROM, NSE_HOLIDAYS_COVERED_THROUGH
    d = pd.Timestamp(d).normalize()
    if d.weekday() >= 4:
        return True
    rest = [d + pd.Timedelta(days=k) for k in range(1, 5 - d.weekday())]      # the weekdays up to Friday
    if str(d.date()) < NSE_HOLIDAYS_COVERED_FROM:
        return False
    if str(rest[-1].date()) > NSE_HOLIDAYS_COVERED_THROUGH:
        # 2026-10-20: past the published calendar the answer is a guess. It is only wrong in a week
        # whose remaining weekdays are holidays (e.g. a Friday holiday makes Thursday the week's close),
        # where the week would silently be read as still open and its signals slip a week. Raising would
        # halt the scan and lose the week, so it warns loudly; scripts/check_calendar_coverage.py goes red
        # from 30 days before expiry so the next year is loaded before this branch is ever reached.
        import warnings
        warnings.warn(f"week_closed_at({d.date()}): NSE holiday calendar ends {NSE_HOLIDAYS_COVERED_THROUGH};"
                      f" a holiday-shortened week cannot be detected. Load the next year into config.py.",
                      RuntimeWarning, stacklevel=2)
        return False
    return all(str(x.date()) in NSE_HOLIDAYS for x in rest)


def _iso_week(d) -> tuple[int, int]:
    y, w, _ = pd.Timestamp(d).isocalendar()
    return int(y), int(w)


# ── CORPORATE ACTIONS: demerger on a HELD position (owner decision 2026-09-15, "B′", standing rule) ──
#
# The book prices positions on RAW closes. A demerger re-bases the listed share DOWN by the value of the
# business carved out (HEG, ex 2026-09-07: 728.25 -> 272.20), and a holder receives shares of the new
# entity for that value. The raw series alone cannot tell that from a crash, so before this the book
# compared the post-demerger price with a pre-demerger stop and booked the spun-off value as a loss
# (HEG: -6.55R, -Rs 1,30,831 on the paper book, into the archive the Oct-1 review reads).
#
# B′ splits the position at the ex-date, using only what was known that day:
#   * the carved-out slice (1 - r of the value, r = ex close / prior close as registered) is REALISED at
#     its market-implied value, prior_close x (1 - r) per share, as a cash credit — no trade, no cost;
#   * the remaining shares carry on, with every price level (entry, stop, risk, targets, trail, peaks)
#     scaled by r, so R keeps its meaning;
#   * from the ex-date that position's backward-looking references (20d SMA, 44w SMA, weekly HLC) are read
#     from a demerger-adjusted view, or the 44w runner line — still full of pre-demerger prices — would
#     fire an immediate `sma_break` and silently undo the credit;
#   * later tranches weigh `_f x ca_scale`: they sell sh0 x _f SHARES (unchanged by a demerger), but those
#     shares now carry only r of the original value.
# Net effect, exactly: the original trade, with (1 - r) of its remaining exposure closed at the prior close.
#
# NOT decided here: how the price SERIES used for new signals should treat a demerger. That is binder §10
# (`data/corporate_actions_demerger_register.csv`, convention UNDECIDED) for the 2026-10-01 review.
#
# Integrity: a registered cliff must actually be in the series. If the vendor has since back-adjusted the
# history (ratio ~ 1), applying B′ would double-count, so it is skipped. A ratio that matches neither is
# refused loudly — an unexplained re-base on a held name is not something to guess about.
CA_CLIFF_ABSENT_TOL = 0.05     # |ex/prior - 1| below this => vendor already continuous => skip B′
CA_CLIFF_MATCH_TOL = 0.02      # |observed/registered - 1| above this => refuse
_CA_SCALED_KEYS = ("en", "stop", "risk0", "tp2", "trail", "pk", "pk_wh", "peak_h", "floor0", "last_mark")


# ── CORPORATE-ACTION HOLD (owner decision 2026-09-16) ────────────────────────────────────────────────
# B′ credits a demerger only once it is REGISTERED. An unregistered one still reads as a crash: the book
# queues a stop on the re-based price and the carved-out value enters the permanent record as a loss.
# Neither existing detector sees it — the adjustment-seam guard compares the cache with the exchange's
# raw close, which an unadjusted demerger matches exactly, and the cleaner's 50% rule is not on the live
# path and misses any spin-off that keeps more than half the value.
#
# So a HELD position is frozen, for a human, the first session it opens or closes >= CA_HOLD_DROP below
# the prior close with nothing registered for that date. Measured 2026-09-16 on the cache (710 names,
# 2019 on): of the 12 demergers the vendor left as a cliff of 15% or more, a 15% trigger catches all 12
# (the 50% rule, 6); single-session drops that deep occur ~78 times a year across the WHOLE universe,
# so on a book holding tens of names the expected alert rate is one to three a year. Most such drops are
# genuine (March 2020, Adani 2023) — the cost of those is a review, which is the point: the card says so,
# and the price is shown, so a genuine crash can still be sold the same day.
CA_HOLD_DROP = 0.15


def _ca_hold_check(p: dict, t: str, s: dict, i: int, d, leg: str, drop: float, reviewed, entry: dict) -> None:
    if i <= 0 or not entry.get(id(p), d) < d:
        return                                              # not held INTO this session
    prev = float(s["c"][i - 1])
    px = float(s["o"][i] if leg == "open" else s["c"][i])
    if prev <= 0:
        return
    move = px / prev - 1.0
    key = (t, str(pd.Timestamp(d).date()))
    if move <= -drop and key not in reviewed:
        p["ca_hold"] = {"date": key[1], "leg": leg, "prior_close": round(prev, 2), "price": round(px, 2),
                        "move_pct": round(move * 100.0, 2),
                        "why": (f"{leg} {move * 100:.1f}% vs the prior close with no registered corporate action "
                                f"— frozen for review: register the event, or record the move as genuine")}


class DemergerCliffMismatch(RuntimeError):
    """A registered demerger's retained ratio does not match what the price series shows."""


def build_demerger_events(ohlcv: dict, rows, **prep_kwargs) -> dict:
    """{ticker: {"ex_date", "retained", "view"}} for registered demergers present in `ohlcv`.

    `rows` are (ticker, ex_date, retained_ratio). The `view` is `prep_weekly_rank` on a copy of that
    ticker with every PRE-ex bar scaled by the retained ratio, built with the same prep kwargs as the book
    it will serve. Post-ex bars are untouched, so the view agrees with raw prices from the ex-date on.
    """
    out: dict = {}
    for ticker, ex_date, retained in rows:
        if ticker not in ohlcv:
            continue
        ex = pd.Timestamp(ex_date).normalize()
        r = float(retained)
        if not 0.0 < r < 1.0:
            raise ValueError(f"{ticker} {ex.date()}: retained ratio {r} must lie in (0, 1)")
        adj = ohlcv[ticker].copy()
        pre = adj.index < ex
        for col in ("Open", "High", "Low", "Close"):
            if col in adj.columns:
                adj.loc[pre, col] = adj.loc[pre, col] * r
        view = prep_weekly_rank({ticker: adj}, **prep_kwargs).get(ticker)
        if view is None:
            continue
        out[ticker] = {"ex_date": ex, "retained": r, "view": view}
    return out


def _apply_demerger(p: dict, s: dict, i: int, d, ev: dict) -> float:
    """Apply B′ to a position held into the ex-date bar `i`. Returns the cash credit (0 if skipped)."""
    r = float(ev["retained"])
    pre, exc = float(s["c"][i - 1]), float(s["c"][i])
    observed = exc / pre if pre > 0 else float("nan")
    if abs(observed - 1.0) < CA_CLIFF_ABSENT_TOL:
        p["ca_skipped"] = {"ex_date": str(pd.Timestamp(d).date()), "observed_ratio": round(observed, 6),
                           "why": "no cliff in the series — the vendor already back-adjusted; B′ would double-count"}
        return 0.0
    if not abs(observed / r - 1.0) <= CA_CLIFF_MATCH_TOL:
        raise DemergerCliffMismatch(
            f"demerger on {pd.Timestamp(d).date()}: registered retained ratio {r:.6f} but the series moved "
            f"{pre:.2f} -> {exc:.2f} (ratio {observed:.6f}). Neither the registered cliff nor a back-adjusted "
            f"series; refusing to re-base a held position on a guess. Check the event's ex-date and ratio.")
    view = ev["view"]
    if len(view["dates"]) != len(s["dates"]):
        raise DemergerCliffMismatch("demerger view is not aligned bar-for-bar with the raw series")
    spin = pre * (1.0 - r)
    credit = float(p["sh"]) * spin
    r_credit = p["frac_left"] * (1.0 - r) * (pre - p["en"]) / p["risk0"]
    p["realized_r"] += r_credit
    p["frac_left"] *= r
    p["ca_scale"] = p.get("ca_scale", 1.0) * r
    for k in _CA_SCALED_KEYS:
        if k in p:
            p[k] = p[k] * r
    p["proceeds"] += credit
    p["ca_view"] = view
    note = {"kind": "demerger", "ex_date": str(pd.Timestamp(d).date()), "retained": round(r, 6),
            "prior_close": round(pre, 2), "spin_value_per_share": round(spin, 2),
            "credit": round(credit, 2), "r_credited": round(r_credit, 4), "shares": round(float(p["sh"]), 4)}
    p.setdefault("ca_notes", []).append(note)
    if "rec" in p:
        p["rec"].setdefault("corporate_actions", []).append(note)
    return credit


def prep_weekly_rank(ohlcv, drop_erratum: bool = False, index_provider=None, drop_rs: bool = False,
                     first_touch: bool = False, base_min: int = 0, base_lookback: int = 8,
                     base_band: float = 0.12, decouple_touch_green: bool = False, green_wait: int = 3,
                     box_breakout: bool = False, box_len: int = 8, box_tight: float = 0.30,
                     box_close_range: bool = False, box_maxrunup: float = 0.0,
                     trend_pullback: bool = False, tp_band: float = 0.05,
                     sr_breakout: bool = False, sr_len: int = 12, sr_test_band: float = 0.03,
                     sr_recent: int = 2, sr_pivot: bool = False, sr_piv_len: int = 14,
                     sr_piv_band: float = 0.03, sr_piv_stop: float = 0.06,
                     zoo_origins: tuple = (), zoo_params: dict | None = None,
                     require_progress: bool = False, slope_min: float | None = None,
                     prior_above_n: int = 0, prior_above_lookback: int = 4,
                     max_ctl_pct: float | None = None, min_body_frac: float | None = None,
                     open_progress: bool = False, complete_weeks_only: bool = False, as_of=None):
    """The live 0093+Nifty-50 prep, with each entry window carrying its CRS-distance rank.

    index_provider (pre-reg 0096): optional callable(ticker) -> pd.Series to override the CRS
    denominator per ticker (e.g. the stock's own sector index). Returning None for a ticker falls
    back to Nifty-50. index_provider=None (default) => Nifty-50 for all => byte-identical 0094 run.

    complete_weeks_only (live, prod-fix 2026-09-15; see `week_closed_at`): the last bar of the week
    the panel is still inside is NOT a weekly close, so no weekly exit is decided on it, and the live
    card signal steps back to the last closed week by the same holiday-aware test. `as_of` is the
    panel's latest session (default: the latest bar across `ohlcv`); pass it explicitly when prepping
    a subset, so a one-ticker view agrees with the panel about which week is open. A ticker whose bars
    stopped in an earlier week is unaffected — the market has closed that week. Off => byte-identical."""
    n50 = pd.read_csv(CRS.NIFTY50_CSV, parse_dates=["date"]).set_index("date")["nifty50_close"].sort_index()
    P = prep(ohlcv, drop_erratum=drop_erratum)
    _open_week = None                                  # the ISO week the panel is still inside, if any
    if complete_weeks_only:
        _as_of = (pd.Timestamp(as_of) if as_of is not None
                  else max((pd.Timestamp(s["dates"][-1]) for s in P.values()), default=None))
        if _as_of is not None and not week_closed_at(_as_of):
            _open_week = _iso_week(_as_of)
    for t, s in P.items():
        c = s["c"]
        s["ema20"] = pd.Series(c).rolling(20).mean().to_numpy()
        idx = pd.DatetimeIndex(s["dates"]); iso = idx.isocalendar()
        keys = list(zip(iso["year"].to_numpy(), iso["week"].to_numpy()))
        weeks, cur, prev = [], [], None
        for i, k in enumerate(keys):
            if prev is not None and k != prev:
                weeks.append(cur); cur = []
            cur.append(i); prev = k
        if cur:
            weeks.append(cur)
        o, h, l = s["o"], s["h"], s["l"]
        wopen = np.array([o[dd[0]] for dd in weeks]); whigh = np.array([h[dd].max() for dd in weeks])
        wlow = np.array([l[dd].min() for dd in weeks]); wclose = np.array([c[dd[-1]] for dd in weeks])
        # weekly VOLUME (sum), aligned to the same ISO-week groups — read only by the zoo detectors
        # (VCP/flag volume tests). Extra data; the frozen 0094 run never reads it => byte-identical.
        _vraw = (ohlcv[t]["Volume"].reindex(pd.DatetimeIndex(s["dates"])).to_numpy(float)
                 if "Volume" in ohlcv[t].columns else np.full(len(c), np.nan))
        wvol = np.array([np.nansum(_vraw[dd]) for dd in weeks])
        wsma = pd.Series(wclose).rolling(44).mean().to_numpy()
        # weekly HLC + 20-WEEK SMA keyed by the weekend day — READ ONLY by the Phase-2 blow-off / 20wk-trail
        # exits (the visual exit forensic showed the giveback tell is a weekly blow-off bar closing in its lower
        # third, and the correct trail reference is the 20-WEEK line, not the 20-day ema20). Extra data only;
        # not read by the frozen run => byte-identical 0094.
        _w20wk = pd.Series(wclose).rolling(20).mean().to_numpy()
        s["wk_hlc"] = {weeks[_j][-1]: (float(whigh[_j]), float(wlow[_j]), float(wclose[_j]),
                       float(_w20wk[_j]) if _w20wk[_j] == _w20wk[_j] else float("nan")) for _j in range(len(weeks))}
        slope = np.full(len(wsma), np.nan); slope[SLOPE_LOOKBACK:] = wsma[SLOPE_LOOKBACK:] / wsma[:-SLOPE_LOOKBACK] - 1.0
        rng = whigh - wlow
        qgreen = (wclose > wopen) & (rng > 0) & ((wclose - wlow) >= 0.5 * rng)
        touch = (wlow <= wsma * (1 + TOUCH_BAND)) & (wclose > wsma)
        idx_series = index_provider(t) if index_provider is not None else None
        if idx_series is None:
            idx_series = n50
        ia = idx_series.reindex(idx, method="ffill").to_numpy(float)
        iw = np.array([ia[dd[-1]] for dd in weeks])
        rs = np.where(iw > 0, wclose / iw, np.nan)
        rs_sma = pd.Series(rs).rolling(CRS_LEN).mean().to_numpy()
        crs_dist = rs / rs_sma - 1.0                                    # the FROZEN rank
        # forensic lever 1: the RS>SMA40(RS) gate blocks the earlier clean near-SMA touch and only clears
        # on the blow-off week; drop_rs lets those earlier touches fire (crs_dist still ranks the fills).
        _rs_term = np.ones(len(rs), bool) if drop_rs else np.nan_to_num(rs > rs_sma, nan=False)
        # forensic lever (winner contrast): the runners had a real BASE near the SMA in the weeks BEFORE the
        # signal; losers fired on a lone blow-off wick descending from far overhead. base_min>0 requires at
        # least base_min of the prior base_lookback weeks to have CLOSED within base_band of the SMA (i.e. a
        # recent base near the line preceded the touch). base_min=0 => off => byte-identical 0094.
        if base_min > 0:
            _near = np.nan_to_num(wclose <= wsma * (1 + base_band), nan=False) & np.nan_to_num(wclose > 0, nan=False)
            _base_ok = np.zeros(len(wclose), bool)
            for _k in range(len(wclose)):
                _lo = max(_k - base_lookback, 0)
                if _k > _lo and _near[_lo:_k].sum() >= base_min:
                    _base_ok[_k] = True
        else:
            _base_ok = np.ones(len(wclose), bool)
        if decouple_touch_green:
            # PHASE-1 entry TIMING lever: the owner's rule is a SEQUENCE — price TOUCHES the SMA (that week may
            # be red / close below the line), THEN you buy the first GREEN week that follows. The base engine
            # instead requires touch AND green on the SAME bar, which pushes the fire onto the explosive reclaim
            # week (extended). Here we ARM on a touch (low in band, uptrend — no green / close>SMA required) and
            # fire on the FIRST green+close>SMA week within green_wait weeks of that touch. off => byte-identical.
            _touched = np.nan_to_num((wlow <= wsma * (1 + TOUCH_BAND)) & (slope >= SLOPE_MIN), nan=False)
            _greenok = (np.nan_to_num(qgreen, nan=False) & np.nan_to_num(wclose > wsma, nan=False)
                        & (np.nan_to_num(slope, nan=-9) >= SLOPE_MIN) & _rs_term & _base_ok)
            wsig = np.zeros(len(wclose), bool); _armed = -1
            for _k in range(len(wclose)):
                if _touched[_k]:
                    _armed = _k + green_wait                     # arm the buy window from this touch
                if _k <= _armed and _greenok[_k]:
                    wsig[_k] = True; _armed = -1                 # first green after the touch — consume the arm
        else:
            # OWNER RULE-FAITHFUL LEVERS (chart review 2026-07-16), default OFF => byte-identical.
            #  slope_min:        C4 — "not even in a proper visible uptrend" (RAIN). The live floor is a
            #                    weak 3%/13wk; a visible uptrend needs a higher bar. None => SLOPE_MIN.
            #  require_progress: C1/C2 — "the setup candle should close ABOVE the previous candle"
            #                    (APOLLOHOSP/RAINBOW). qgreen only checks close>open, so a green candle
            #                    inside a downswing qualifies (RAINBOW closed 1444.8 vs prior 1454.3).
            _slope_floor = SLOPE_MIN if slope_min is None else slope_min
            _prog = np.ones(len(wclose), bool)
            if require_progress:
                _prog = np.zeros(len(wclose), bool)
                _prog[1:] = wclose[1:] > wclose[:-1]
            # OWNER LEVER C5 — "it was already BELOW our SMA and one candle we bought it"
            # (ZFCVINDIA 2024-05-31: 6 straight weeks -7..-10% BELOW the SMA, then ONE +30% candle closes
            #  +15% above -> fires. RCF 2024-11-29: 5 of 6 weeks below, one +15% candle -> fires.)
            # The touch rule (low<=SMA*1.07 AND close>SMA) cannot distinguish a genuine PULLBACK (price
            # above the line, dips to it, bounces) from a RECOVERY THROUGH the line from below — both
            # satisfy it. The 44w SMA lags, so slope still reads "rising" after weeks of price below it.
            # prior_above_n>0 requires >= n of the prior `prior_above_lookback` weeks to have CLOSED ABOVE
            # the SMA, i.e. we were already in an uptrend above the line. (Distinct from base_min, which
            # requires closes NEAR/below the SMA within a band.) 0 => off => byte-identical.
            _prior_above = np.ones(len(wclose), bool)
            if prior_above_n > 0:
                _ab = np.nan_to_num(wclose > wsma, nan=False)
                _prior_above = np.zeros(len(wclose), bool)
                for _k in range(len(wclose)):
                    _lo = max(_k - prior_above_lookback, 0)
                    if _k > _lo and _ab[_lo:_k].sum() >= prior_above_n:
                        _prior_above[_k] = True
            # OWNER LEVER 2026-07-16 — "only buy trades that had a solid green candle of less than 5
            # percent ... so this solves the problem of R". A SELECTION lever, not a stop truncation:
            # the stop IS the signal-week low, so (close - low)/close is R itself. Requiring it small
            # picks trades whose geometry is naturally tight, instead of forcing the stop up (which is
            # what max_risk_pct did, and it lost — FINDING_owner_6040_poscap.md). PIT-safe: signal-week
            # values only. None => off => byte-identical.
            _small = np.ones(len(wclose), bool)
            if max_ctl_pct is not None:
                _small = np.nan_to_num((wclose - wlow) / wclose <= max_ctl_pct, nan=False)
            # "SOLID green" — the body (open->close) must be a real fraction of the candle's range, not a
            # doji/wick. qgreen only asks close>open and close in the upper half. (Owner's SOBHA note:
            # "it should have been green as well as a body".) None => off => byte-identical.
            _body = np.ones(len(wclose), bool)
            if min_body_frac is not None:
                _rng2 = whigh - wlow
                _body = np.nan_to_num(np.where(_rng2 > 0, (wclose - wopen) / np.where(_rng2 > 0, _rng2, 1.0),
                                               0.0) >= min_body_frac, nan=False)
            # OWNER LEVER 2026-07-16 (chart review r3, ASAHIINDIA + COHANCE) — "the open price of current
            # week should be higher than the previous". The signal week must OPEN above the prior week's
            # OPEN, i.e. the setup is not forming inside a downswing. DISTINCT from require_progress,
            # which compares CLOSES and passes on both of the owner's cases:
            #   ASAHIINDIA 2024-07-22  open 610.67 vs prior 651.40 -> blocked (close test passes)
            #   COHANCE    2025-02-17  open 1090.00 vs prior 1165.05 -> blocked (close test passes)
            # PIT-safe (signal-week condition). False => off => byte-identical.
            _oprog = np.ones(len(wclose), bool)
            if open_progress:
                _oprog = np.zeros(len(wclose), bool)
                _oprog[1:] = wopen[1:] > wopen[:-1]
            wsig = ((slope >= _slope_floor) & qgreen & touch & (wclose > wsma) & _rs_term & _base_ok
                    & _prog & _prior_above & _small & _body & _oprog)
        # PHASE-1 entry lever (owner's GAIL case): the flat-base / Darvas-box breakout. Some leaders never pull
        # BACK to the SMA — they consolidate in a tight range ABOVE the rising line and let the SMA rise INTO
        # them (a TIME correction), then break out. The touch rule (low<=SMA*1.07) is blind to this. box_breakout
        # ARMS an additive signal: a tight base (range<=box_tight) that held ABOVE the SMA for box_len weeks in
        # an uptrend, then a GREEN week CLOSES above the box high. Stop = box low. off => byte-identical 0094.
        _stop_arr = wlow.astype(float).copy()
        _origin = np.where(np.nan_to_num(wsig, nan=False), 0, -1).astype(int)   # 0=touch, 1=box, 2=trend, 3=sr
        if box_breakout:
            _bsig = np.zeros(len(wclose), bool); _box_lo = np.full(len(wclose), np.nan)
            for _k in range(box_len, len(wclose)):
                if not (np.nan_to_num(slope[_k], nan=-9) >= SLOPE_MIN):
                    continue
                _bh = whigh[_k - box_len:_k].max(); _bl = wlow[_k - box_len:_k].min()
                # tightness test: CLOSE-range (box_close_range) ignores lone wick spikes that inflate the hi-lo
                # range and wrongly reject a real base (the MAZDOCK miss — an Apr-22 spike blocked a tight base).
                if box_close_range:
                    _ch = wclose[_k - box_len:_k].max(); _cl = wclose[_k - box_len:_k].min()
                    _tight_ok = (_cl > 0 and (_ch - _cl) / _cl <= box_tight)
                else:
                    _tight_ok = (_bl > 0 and (_bh - _bl) / _bl <= box_tight)
                if not _tight_ok:
                    continue                                            # base not tight enough
                # late-cycle guard: skip a breakout on a name already parabolic (52-wk run-up > box_maxrunup) —
                # the ASTRAL top was a REAL box that broke out after a 3x year and rolled over. off (0) => no guard.
                if box_maxrunup and _k >= 52 and wclose[_k - 52] > 0 and wclose[_k] / wclose[_k - 52] - 1 > box_maxrunup:
                    continue
                _sm = wsma[_k]
                if not (_sm == _sm and np.nanmin(wclose[_k - box_len:_k]) > _sm):
                    continue                                            # base did not hold above the SMA
                if (np.nan_to_num(qgreen[_k], nan=False) and wclose[_k] > _bh
                        and _rs_term[_k] and np.nan_to_num(_base_ok[_k], nan=False)):
                    _bsig[_k] = True; _box_lo[_k] = _bl                 # breakout — stop at the box low
            # additive: a week already firing the touch signal keeps its own (tighter) stop.
            # (Assign the box stop ONLY to NEW box weeks — writing _stop_arr in-loop corrupted the
            #  stop of touch weeks that also met the box condition; masked-assign fixes that.)
            _new_box = _bsig & ~np.nan_to_num(wsig, nan=False)
            _stop_arr[_new_box] = _box_lo[_new_box]
            wsig = np.nan_to_num(wsig, nan=False) | _new_box
            _origin[_new_box] = 1
        # PHASE-1 setup #3 — TREND CONTINUATION (owner's VBL case): a leader in a strong 44-SMA uptrend that
        # rides ABOVE the line and pulls back only shallowly — to the 20-WEEK MA — never reaching the 44-SMA
        # touch band. Distinct from setup #1 (needs low near the 44) and #2 (needs a tight flat base). Arms when
        # in an uptrend the week's low tags the 20wk MA (within tp_band) while still ABOVE the 44-SMA, closes
        # green above the 20wk. Stop = pullback low. off => byte-identical 0094.
        if trend_pullback:
            _w20 = pd.Series(wclose).rolling(20).mean().to_numpy()
            _tsig = (np.nan_to_num(slope, nan=-9) >= SLOPE_MIN) & np.nan_to_num(qgreen, nan=False) & _rs_term
            _tsig &= np.nan_to_num(wlow <= _w20 * (1 + tp_band), nan=False)      # pulled back to the 20wk MA
            _tsig &= np.nan_to_num(wclose > _w20, nan=False)                     # closed back above the 20wk
            _tsig &= np.nan_to_num(wlow > wsma * (1 + TOUCH_BAND), nan=False)    # but NOT a 44-SMA touch (distinct)
            _tsig = _tsig & ~np.nan_to_num(wsig, nan=False)                      # additive to touch+box
            wsig = np.nan_to_num(wsig, nan=False) | _tsig
            _origin[_tsig] = 2
        # PHASE-1 setup #4 — SUPPORT/RESISTANCE BREAKOUT: a horizontal resistance (a prior swing high TESTED
        # >=2 times) that price has sat UNDER, then a GREEN week CLOSES above it in an uptrend. Looser than the
        # box (#2 needs a tight range); this only needs a tested level + a clean break. Stop = the base low
        # under the resistance. off => byte-identical 0094.
        if sr_breakout:
            _srsig = np.zeros(len(wclose), bool); _sr_lo = np.full(len(wclose), np.nan)
            for _k in range(sr_len, len(wclose)):
                if not (np.nan_to_num(slope[_k], nan=-9) >= SLOPE_MIN
                        and np.nan_to_num(qgreen[_k], nan=False) and _rs_term[_k]):
                    continue
                _lo = _k - sr_len; _res = whigh[_lo:_k].max()                     # prior swing-high resistance
                _tested = int(np.sum(whigh[_lo:_k] >= _res * (1 - sr_test_band))) # times the level was hit
                _sm = wsma[_k]
                if (_tested >= 2 and wclose[_k - 1] <= _res and wclose[_k] > _res  # sat under, now breaks out
                        and _sm == _sm and wclose[_k] > _sm):                      # above the 44 (uptrend)
                    _srsig[_k] = True; _sr_lo[_k] = wlow[_lo:_k].min()             # stop = base low
            _srsig = _srsig & ~np.nan_to_num(wsig, nan=False)
            _stop_arr[_srsig] = _sr_lo[_srsig]                                     # only NEW weeks (don't corrupt touch stops)
            wsig = np.nan_to_num(wsig, nan=False) | _srsig
        # PHASE-1 setup #4b — PROPER pivot-based S/R breakout (chart-validated, replaces the crude trailing-high
        # version whose 33% stops were a mirage). A resistance LEVEL = >=2 PIVOT HIGHS clustered within
        # sr_piv_band of each other (price rejected there repeatedly); a green week closes above it in an
        # uptrend; stop = level*(1-sr_piv_stop) — just below the broken resistance (now support). off => identical.
        if sr_pivot:
            _piv = np.zeros(len(whigh), bool); _sp_lo = np.full(len(wclose), np.nan)
            for _i in range(2, len(whigh) - 2):
                if whigh[_i] >= whigh[_i - 2:_i + 3].max():
                    _piv[_i] = True
            _spsig = np.zeros(len(wclose), bool)
            for _k in range(sr_piv_len, len(wclose)):
                if not (np.nan_to_num(slope[_k], nan=-9) >= SLOPE_MIN
                        and np.nan_to_num(qgreen[_k], nan=False) and _rs_term[_k]):
                    continue
                _pv = [whigh[_i] for _i in range(_k - sr_piv_len, _k - 1) if _piv[_i]]
                if len(_pv) < 2:
                    continue
                _lvl = float(np.median(_pv))
                _near = int(np.sum([abs(p / _lvl - 1) <= sr_piv_band for p in _pv]))
                _sm = wsma[_k]
                if (_near >= 2 and wclose[_k - 1] <= _lvl and wclose[_k] > _lvl
                        and _sm == _sm and wclose[_k] > _sm):
                    _spsig[_k] = True; _sp_lo[_k] = _lvl * (1 - sr_piv_stop)      # tight stop below the level
            _spsig = _spsig & ~np.nan_to_num(wsig, nan=False)
            _stop_arr[_spsig] = _sp_lo[_spsig]                                    # only NEW weeks (don't corrupt touch stops)
            wsig = np.nan_to_num(wsig, nan=False) | _spsig
            _origin[_spsig] = 3
        # PHASE-1 setups #5-9 — the TraderLion pattern zoo (VCP / flag / cup&handle / ascending base /
        # double bottom). Pure detectors in nq.research.setups, wired here ADDITIVELY (each & ~wsig, so
        # touch/box/trend/sr are never relabeled) with origins 4-8. zoo_origins=() (default) => off =>
        # byte-identical 0094. Chart-validated before trust (scripts/render_chart.py).
        if zoo_origins:
            from nq.research import setups as _zoo
            _zp = zoo_params or {}
            for _org in zoo_origins:
                _zsig, _zstop = _zoo.ZOO[_org][1](wopen, whigh, wlow, wclose, wvol, wsma, slope,
                                                  _rs_term, **_zp.get(_org, {}))
                _znew = np.nan_to_num(_zsig, nan=False) & ~np.nan_to_num(wsig, nan=False)
                _stop_arr[_znew] = _zstop[_znew]
                wsig = np.nan_to_num(wsig, nan=False) | _znew
                _origin[_znew] = _org
        s["weekend"] = {dd[-1] for dd in weeks}
        _last_is_open = _open_week is not None and _iso_week(s["dates"][weeks[-1][-1]]) == _open_week
        if _last_is_open:
            s["weekend"].discard(weeks[-1][-1])        # a partial week's last bar is not a weekly close
        # WEEKLY ATR(10) in PRICE units — read only by the `stop_atr_mult` lever (owner spec 2026-07-16).
        # Measured: weekly ATR median = 7.83% of price, so 1.0x ~= today's 7.1% median stop width. (The
        # repo's "2.5x/4x ATR" results are DAILY-ATR multiples; daily ATR ~3.5%, so they do NOT transfer.)
        _watr = pd.Series(whigh - wlow).rolling(10).mean().to_numpy()
        # 44-WEEK SMA keyed by the weekend day — read only by the scaled_exit runner tranche
        # ("ride until a weekly close below the SMA"). Extra data => byte-identical when unused.
        s["wsma_at"] = {weeks[_j][-1]: (float(wsma[_j]) if wsma[_j] == wsma[_j] else float("nan"))
                        for _j in range(len(weeks))}
        s["atr_at"] = {}
        s["entry_win"] = {}
        _wsflag = np.nan_to_num(wsig, nan=False)
        for k in np.flatnonzero(_wsflag):
            if k + 1 >= len(weeks):
                continue
            # forensic lever: first-touch — if the prior 1-2 weeks also fired, this is a LATER fire up the
            # same leg (the blow-off); keep only the FIRST fire of a consecutive run. Off => byte-identical.
            if first_touch and ((k >= 1 and _wsflag[k - 1]) or (k >= 2 and _wsflag[k - 2])):
                continue
            edays = weeks[k + 1]
            s["entry_win"][edays[0]] = (edays, float(_stop_arr[k]), float(whigh[k]), float(crs_dist[k]),
                                        float(wsma[k]) if wsma[k] == wsma[k] else float(_stop_arr[k]), int(_origin[k]))
            s["atr_at"][edays[0]] = float(_watr[k]) if _watr[k] == _watr[k] else float("nan")
        # LIVE actionable signal (latest COMPLETED week) + its rank — read only by the paper runner.
        # Completeness guard (fault F7): only ever surface a card from a COMPLETED weekly bar, never a
        # partial week the backtest doesn't score. weekday()>=4 = Friday or a Saturday NSE session.
        # Robustness (2026-07-13): if the run lands MID-WEEK (data extends into a new partial week),
        # step back to the last COMPLETED week so the board still shows last week's fresh buys — a
        # Monday-data run otherwise found 0 signals and every card fell through to HOLD.
        s["last_signal"] = None
        _ws = np.nan_to_num(wsig, nan=False)
        li = len(weeks) - 1
        if complete_weeks_only:
            # Same test as the exits: step back only from the OPEN week, and a closed week counts even
            # when it ended on a Thursday before a Friday holiday (the weekday rule dropped those cards).
            if li >= 1 and _last_is_open:
                li -= 1
            _li_closed = li >= 0 and not (li == len(weeks) - 1 and _last_is_open)
        else:
            if li >= 1 and pd.Timestamp(s["dates"][weeks[li][-1]]).weekday() < 4:
                li -= 1                                        # current week partial -> last completed week
            _li_closed = li >= 0 and pd.Timestamp(s["dates"][weeks[li][-1]]).weekday() >= 4
        if _li_closed and _ws[li]:
            s["last_signal"] = {"fri_idx": int(weeks[li][-1]), "lo": float(wlow[li]),
                                "hi": float(whigh[li]), "rank": float(crs_dist[li])}
    return P


def grade_a_entries(P, top_n: int = 5, *, mem=None, filter_before_rank: bool = False) -> set:
    """The set of (ticker, entry_day_idx) whose signal is TOP-N by CRS distance in its setup week —
    'Grade A'. Passed to backtest(a_grade=...) to trade only A, and used to filter the OPEN cards.
    Entry windows that start the same ISO week came from the same setup Friday, so ranking them by
    CRS distance and keeping the top-N is exactly the weekly A/B split shown on the cards.

    D6 / B-3 (oct1_binder_decisions.md §4) — `filter_before_rank`, DEFAULT OFF.

    The divergence: this function ranks ALL signals, while the card pipeline drops non-members and
    degenerate bands FIRST. So a name the book can never hold can occupy a top-5 slot, be refused at
    fill (`backtest` gates membership at the fill, AFTER the a_grade test), and waste the slot — while
    the card promotes a name the book will never take.

    Why it is gated rather than simply fixed. Filtering before ranking PROMOTES a different name into
    the top-5, which changes which trades the book takes — not only for this week but for every
    historical week. That is a change to the record, not a defect fix, so it cannot ride in as one.
    OFF is byte-identical to the 0094 run of record; turning it ON is an owner decision at a review,
    and it would require re-anchoring anything measured on the old A-set.

    Pass `mem` to apply the membership test; a degenerate band (`hi <= lo`, which is what the card's
    `entry <= stop` collapses to before a stop is computed) is dropped whenever the gate is on.
    """
    from collections import defaultdict
    by_week = defaultdict(list)
    for t, s in P.items():
        dates = s["dates"]
        for e0, win in s["entry_win"].items():
            if filter_before_rank:
                _lo, _hi = float(win[1]), float(win[2])
                if not _hi > _lo:
                    continue                                  # no band to buy inside
                if mem is not None and not ticker_in_index_on(t, pd.Timestamp(dates[e0]).date(), mem):
                    continue                                  # the book could never hold it
            iso = pd.Timestamp(dates[e0]).isocalendar()
            by_week[(int(iso.year), int(iso.week))].append((float(win[3]), t, e0))
    a = set()
    for lst in by_week.values():
        lst.sort(key=lambda x: -x[0])
        for _rank, t, e0 in lst[:top_n]:
            a.add((t, e0))
    return a


def _fill_rr(s: dict, o_: dict, fill: float, scaled_exit: dict | None, max_risk_pct: float | None,
             stop_atr_mult: float | None, stop_widen_pct: float) -> float:
    """Reward:risk of an in_range fill, against the INITIAL signal geometry (the `min_rr_at_fill` lever).

    Target = the +tp1_r tranche level the card prints: E0 + tp1_r x (E0 - stop(E0)), where E0 is the signal
    week's close (the card's ``cur``) when strictly inside the band (lo, hi), else the band midpoint, exactly
    as `run_bhanushali_cron` builds the card; ``tp1_r`` is ``scaled_exit['tp1_r']`` (2.0 when no scaled exit).
    Risk uses the stop the engine will record at the FILL (same lifts as the sizing block). A fill at E0
    scores ``tp1_r``; a gap-up fill scores less. Returns +inf when the fill is not above its stop (the
    engine's own ``en > st`` test then decides). Read-only: touches no engine state."""
    def stop_at(en: float) -> float:
        st = o_["lo"]
        if stop_atr_mult:
            atr = o_.get("atr", float("nan"))
            if atr == atr and atr > 0:
                st = en - stop_atr_mult * atr
        if max_risk_pct is not None:
            st = max(st, en * (1.0 - max_risk_pct))
        if stop_widen_pct:
            st = en - (en - st) * (1.0 + stop_widen_pct)
        return st
    e0_idx = min(o_["days"]) - 1                           # last session of the signal week
    cur = float(s["c"][e0_idx]) if e0_idx >= 0 else float("nan")
    e0 = cur if (cur == cur and o_["lo"] < cur < o_["hi"]) else (o_["lo"] + o_["hi"]) / 2.0
    tp1_r = float(scaled_exit.get("tp1_r", 2.0)) if scaled_exit else 2.0
    target = e0 + tp1_r * (e0 - stop_at(e0))
    st_fill = stop_at(fill)
    if not fill > st_fill:
        return float("inf")
    return (target - fill) / (fill - st_fill)


def backtest(P, mem, *, cost_off: bool = False, ledger: list | None = None,
             start: str | None = None, return_state: bool = False,
             vol_target: tuple | None = None, eq0: float | None = None,
             uncapped: bool = False, a_grade: set | None = None,
             tp_on_high: bool = False, early_cut_pct: float = 0.0, early_cut_weeks: int = 2,
             trail_always: bool = False, trail_after: int = 2, cap_weeks: int = 0,
             lockin_mfe: float = 0.0, lockin_at: float = 1.0,
             chand_pct: float = 0.0, chand_after_r: float = 0.0,
             soft_stop_pct: float = 0.0, stop_widen_pct: float = 0.0, disaster_floor_pct: float = 0.0,
             min_stop_pct: float = 0.0, min_stop_atr20: float = 0.0, min_stop_mode: str = "skip",
             lh_arm_r: float = 0.0, lh_n: int = 2, no_time_cap: bool = False,
             trendhold_pct: float = 0.0, blowoff_arm_r: float = 0.0, blowoff_third: float = 0.34,
             wk20_trail_pct: float | None = None,
             risk_pct: float | None = None, max_positions: int = 0,
             entry_band: float | None = None, entry_strict: bool = False,
             ext_cap: float | None = None, ext_cap_touch_only: bool = False, fill_order: str = "crs",
             exit_by_origin: dict | None = None, conv_score: dict | None = None,
             ext_floor: float | None = None, entry_mode: str = "in_range",
             stop_atr_mult: float | None = None, buystop_buffer: float = 0.0,
             scaled_exit: dict | None = None, hard_stop: bool = False,
             max_risk_pct: float | None = None, max_notional_pct: float | None = None,
             stale_absent_days: int = 0, demerger_events: dict | None = None,
             ca_hold_drop: float = 0.0, ca_reviewed=None, ca_hold_weekly_exit: bool = False,
             position_log: list | None = None,
             event_log: list | None = None, entry_size_scale_by_week: dict | None = None,
             log_fills: bool = False,
             min_rr_at_fill: float | None = None, whole_shares: bool = False,
             quarantine: dict | None = None, pretrade_refusal=None,
             no_fill_at_or_below_stop: bool = False, stop_rule: str = "engine", lock_exit=None):
    """W89's weekly engine with ONE change: fillable candidates are attempted strongest-CRS-first.
    start/return_state mirror W89's live kwargs (defaults preserve the 0094 run of record).

    vol_target (pre-reg 0095): when set = (target_annual, window, floor), de-gross the SIZING equity
    by the shared O-009 scalar so fills shrink when the book's trailing realised vol is above target.
    None (default) => sizing_eq == eq exactly => byte-identical to the 0094 run of record.

    eq0: starting-capital override. None (default) => EQ0 (the ₹10L paper book). A very large eq0
    makes the book UNCAPPED — cash never runs out, so EVERY fillable signal enters and gets tracked
    (the signal ledger), not just the capital-constrained subset. Per-trade R / return_pct are
    capital-independent, so an uncapped run is the correct per-signal lifecycle; its NAV is ignored.

    stale_absent_days (constitution B-1): force-close a held name that has printed NO bar for this
    many consecutive sessions, at its LAST TRADED price, reason "stale". Mirrors the momentum
    engine's ``nq.engine.portfolio.STALE_ABSENT_DAYS`` (10) rather than inventing a new parameter.
    When ON, an absent holding is also marked to its last traded close in the NAV sum instead of its
    ENTRY price. 0 (default) => OFF => byte-identical to the 0094 run of record, which freezes such
    a position forever and carries it at cost (the B-1 bug, captured in tests/test_r94_golden.py).

    position_log: an optional list the caller owns. When given, one row per held name per session is
    APPENDED to it — date, ticker, shares, mark price, notional, whether the mark was an absent-bar
    mark, entry/stop/risk0, and the book's cash and equity that session. Observation only: nothing
    written here is ever read back, so the engine cannot behave differently for its presence, and
    None (the default) is byte-identical by construction (tests/test_r94_position_log.py). It exists
    because `curve` recorded what the book was worth each day and nothing recorded what it HELD, so
    no weights/concentration/marginal-risk question was answerable from a committed artifact.

    log_fills: with `event_log`, ALSO append a `fill` event (the exact entry, original shares, initial stop, risk
    basis and ADV tier) and an `exit` event (the exact final exit price) per trade — the ledger rounds both to
    2 dp, which cannot support the call-record accounting check (owner 2026-11-29). Observation only; off by
    default, so every existing event stream (the Rs 10L book's) is unchanged.
    event_log: an optional list the caller owns. When given, one row is APPENDED per management event —
    `partial_book` (a tp1/tp2 tranche, the pattern tranche, or the runner cap), `stop_ratchet` (lock-in
    or chandelier), `trail_update` (the 20-SMA trail moving) and `halt` (a corporate-action freeze) —
    each carrying event_seq, trade_id, event_date, price, fraction, stop_before/stop_after,
    frac_left_after, shares_after and a reason_code (06_habit_ledger_spec.md §1.3). Observation only:
    nothing written is read back, so None (the default) is byte-identical by construction
    (tests/test_r94_management_events.py).

    It exists because `curve` says what the book was WORTH, `position_log` says what it HELD, and
    neither says what was DONE to a position between entry and exit. A weekly snapshot cannot be
    differentiated back into events — the fraction and the fill price are gone by the next Saturday.
    `manual_override` from the spec is deliberately ABSENT: the engine cannot know about an owner's
    discretionary deviation, and that remains a declared hole rather than an empty column.

    demerger_events (owner decision 2026-09-15, "B′", standing rule): {ticker: event} from
    `build_demerger_events`. A position held INTO a registered ex-date realises the carved-out value as a
    cash credit and carries on re-based — see `_apply_demerger` and the block comment above it. None
    (default) => no event can fire => byte-identical to the 0094 run of record and the live golden cells.

    ca_hold_drop (owner decision 2026-09-16, the corporate-action HOLD): a position held into a session
    that OPENS or CLOSES at least this far below the prior close, on a date with no registered demerger
    and no owner review in `ca_reviewed` ({(ticker, 'YYYY-MM-DD')}), is FROZEN — no fill, no tranche, no
    exit — and carries `ca_hold` until the owner resolves it: register the event (B′ then re-bases it)
    or record the move as genuine (the rules then run as if the hold never existed). See CA_HOLD_DROP.
    0.0 (default) => OFF => byte-identical.

    quarantine (prod-fix 2026-11-08, DATA QUARANTINE; None = OFF => byte-identical): {ticker: last_good_date}.
    A position in a quarantined ticker is FROZEN on every session AFTER its last-good date - no fill, no
    tranche, no ratchet, no exit - because the price series behind it failed the data guards (see
    nq.data.data_quarantine). Its stop and levels stay at their last good values, and it carries
    `data_quarantine` (the last-good date) for the card, and is marked to market at its last GOOD close
    (`q_mark`), not the suspect one. An exit already pending from good data is not cleared. Sessions on or
    before the last-good date run as normal.

    min_rr_at_fill (research lever, 2026-11-02; None = OFF => byte-identical): skip an in_range fill whose
    reward:risk AT THE FILL is below this. R:R = (target - fill) / (fill - stop), where `target` is the +tp1_r
    tranche level of the INITIAL signal geometry (the card's: reference entry E0 + tp1_r x (E0 - stop(E0)), E0 =
    the signal-week close, or the band midpoint when the close is not strictly inside the band) and `stop` is the
    stop the record would use at the fill. The engine re-bases its own target on the actual fill, so a fill that
    gaps UP through the signal geometry keeps its taught target out of reach while the book still sizes to it;
    this lever is the test of skipping those. Applied in the in_range path only (see `_fill_rr`).

    whole_shares (research lever, 2026-11-02; False = OFF => byte-identical): round entry share counts DOWN to
    whole shares (a broker cannot fill 37.4 shares) and sell tranches in whole shares rounded down, the remainder
    riding in the runner. A fill that rounds to zero shares is skipped. The tranche R weights use the shares
    actually sold. Record-fidelity lever, not an edge."""
    vt_ann, vt_win, vt_floor = vol_target if vol_target else (0.0, 42, 1.0)
    _EQ0 = EQ0 if eq0 is None else float(eq0)
    # whole_shares: tranche sizes round DOWN to whole shares (1e-9 absorbs 2.0000000000000004-style float noise).
    # OFF => identity, so every share count is the very same float as before (byte-identical).
    _wsh = (lambda x: float(math.floor(x + 1e-9))) if whole_shares else (lambda x: x)
    dts = pd.DatetimeIndex(sorted(set().union(*[set(s["dates"]) for s in P.values()])))
    dts = dts[dts >= pd.Timestamp(start or START)]
    didx = {t: {d: i for i, d in enumerate(s["dates"])} for t, s in P.items()}
    eq = cash = _EQ0
    op: dict[str, dict] = {}
    orders: dict[str, dict] = {}
    curve = []; T = []; skipped_cash = 0; activations = 0
    # B′: entry day of each position on a ticker with a registered demerger, keyed by the position
    # object's id so no field is added to positions that no event touches (keeps golden state identical).
    _ca_entry: dict[int, pd.Timestamp] = {}
    # MANAGEMENT EVENT STREAM (2026-09-27, owner-authorised; 06_habit_ledger_spec.md §1.3).
    # Observation only, exactly like `position_log`: rows are appended to a list the CALLER owns and
    # nothing here is ever read back, so None (the default) is not merely "off" — the engine cannot
    # behave differently for its presence. Entry dates live in a side table keyed by the position
    # object's id, mirroring `_ca_entry`, so no field is added to positions that no event touches.
    #
    # Why it exists. `curve` says what the book was worth and `position_log` says what it HELD, but
    # neither says what was DONE to a position between entry and exit. Partial bookings and stop
    # ratchets were nowhere: the downstream ledger declares them as a hole, 0146 found the
    # capital book had realised money five times while closing once, and 0109 and 0117 both needed
    # event-level reconstruction that did not exist. A weekly position snapshot cannot be
    # differentiated back into events — the fraction and the fill price are gone.
    _ev_entry: dict[int, str] = {}
    _ev_seq = [0]

    def _emit(tkr: str, p_: dict, kind: str, *, date, price=None, fraction=None,
              stop_before=None, stop_after=None, reason: str | None = None, extra: dict | None = None) -> None:
        if event_log is None:
            return
        _ev_seq[0] += 1
        entry_d = _ev_entry.get(id(p_))
        event_log.append({
            "event_seq": _ev_seq[0],
            "trade_id": f"{tkr}:{entry_d}" if entry_d else None,
            "ticker": tkr,
            "entry_date": entry_d,
            "event_date": str(pd.Timestamp(date).date()),
            "event_type": kind,
            "price": None if price is None else round(float(price), 4),
            "fraction": None if fraction is None else round(float(fraction), 6),
            "stop_before": None if stop_before is None else round(float(stop_before), 4),
            "stop_after": None if stop_after is None else round(float(stop_after), 4),
            "frac_left_after": round(float(p_.get("frac_left", float("nan"))), 6),
            "shares_after": round(float(p_.get("sh", float("nan"))), 4),
            "reason_code": reason,
            **(extra or {}),
        })
    _ca_reviewed = frozenset(ca_reviewed or ())
    # B-1 NAV-mark selector, bound once (gate OFF => the frozen entry-price mark, byte-identical).
    _absent_mark = ((lambda p_: p_.get("last_mark", p_["en"])) if stale_absent_days
                    else (lambda p_: p_["en"]))
    eq_hist: list[float] = []                       # book equity by day (for the vol-target scalar; prior-day only)
    for d in dts:
        dd = d.date()
        # ── manage opens: EXACT 0089/0093 exit logic (pending Monday fills, weekly-close decisions) ──
        for t in list(op):
            p = op[t]; i = didx[t].get(d)
            if i is None:
                # CONSTITUTION B-1: a held name with no bar today used to be skipped unconditionally
                # — exit logic never ran again (a suspended/delisting holding froze forever) and the
                # NAV sum marked it at ENTRY price. stale_absent_days mirrors the momentum engine's
                # STALE_ABSENT_DAYS: after N consecutive absent sessions, force-close at the LAST
                # TRADED price with reason "stale". 0 => OFF => byte-identical (the frozen 0094 run).
                if stale_absent_days:
                    p["absent_run"] = p.get("absent_run", 0) + 1
                    if p["absent_run"] >= stale_absent_days:
                        px = float(p.get("last_mark", p["en"]))
                        xp = p["sh"] * px
                        got = xp * (1 - _cost_leg(p["adv"], xp, cost_off))
                        cash += got; p["proceeds"] += got; p["stt"] += xp * STT_PCT
                        r_rest = (px - p["en"]) / p["risk0"]
                        if scaled_exit:
                            R = p["realized_r"] + p["frac_left"] * r_rest
                        else:
                            R = 0.5 * 2.0 + 0.5 * r_rest if p["half_done"] else r_rest
                        T.append(dict(R=R, reason="stale", held=p["weeks"], half=p["half_done"]))
                        if "rec" in p:
                            p["rec"].update(exit_date=d, exit_px=round(float(px), 2), reason="stale",
                                            held_weeks=p["weeks"], R=round(float(R), 3),
                                            net_pnl=round(float(p["proceeds"] - p["cash_out"]), 2),
                                            stt_paid=round(float(p["stt"]), 2),
                                            stale_absent_sessions=int(p["absent_run"]))
                            log_fills and _emit(t, p, "exit", date=d, price=px, fraction=p.get("frac_left"), reason="exit")
                            ledger.append(p["rec"])
                        del op[t]
                continue
            s = P[t]
            # B′: on the first bar on/after a registered ex-date, re-base a position that was held INTO it
            # (entered strictly before the ex-date). From then on it reads the demerger-adjusted view.
            if demerger_events and t in demerger_events:
                _ev = demerger_events[t]
                if ("ca_view" not in p and "ca_skipped" not in p and i > 0 and d >= _ev["ex_date"]
                        and _ca_entry.get(id(p), d) < _ev["ex_date"]):
                    cash += _apply_demerger(p, s, i, d, _ev)
                if "ca_view" in p:
                    s = p["ca_view"]
            p["absent_run"] = 0
            p["last_mark"] = float(s["c"][i])      # last TRADED close (the B-1 stale-exit price)
            if quarantine and t in quarantine and d > quarantine[t]:
                p["data_quarantine"] = str(pd.Timestamp(quarantine[t]).date())
                if "q_mark" not in p:               # NAV carries it at its last GOOD close, never the suspect one
                    _gi = max((k for k, dd in enumerate(s["dates"]) if pd.Timestamp(dd) <= pd.Timestamp(quarantine[t])),
                              default=None)
                    p["q_mark"] = float(s["c"][_gi]) if _gi is not None else float(p["en"])
                continue                            # suspect data: keep the position, move nothing; a pending
                                                    # exit decided from GOOD data is left untouched, so it is
                                                    # still surfaced on the card (the fill price is not booked)
            # CORPORATE-ACTION HOLD: the OPEN gap is checked before any pending fill (a demerger re-bases
            # at the open, and a queued exit filling there would book the carved-out value as a loss);
            # the CLOSE move is checked after the day's fills. Both use only prices known at that point.
            if ca_hold_drop and "ca_view" not in p and "ca_hold" not in p:
                _had_hold = "ca_hold" in p
                _ca_hold_check(p, t, s, i, d, "open", ca_hold_drop, _ca_reviewed, _ca_entry)
                if event_log is not None and not _had_hold and "ca_hold" in p:
                    _emit(t, p, "halt", date=d, price=p["ca_hold"]["price"],
                          reason=f'ca_hold_open_{p["ca_hold"]["move_pct"]}pct')
            if "ca_hold" in p:
                # INTERIM HOLD CAP (owner 2026-12-08, Part A1): no hold survives past the next weekly close. A hold
                # still unresolved at the first weekly close AFTER its trigger session exits at that close as
                # 'ca_pending_confirmation'. If a source later confirms the corporate action (registered event or
                # GENUINE_MOVE review), the replay never triggers the hold, so the record is restated: the position
                # is kept (bonus/demerger re-based by B′), no loss booked. Off (False) => byte-identical.
                if (ca_hold_weekly_exit and i in s["weekend"]
                        and str(pd.Timestamp(d).date()) > p["ca_hold"]["date"]):
                    px = float(s["c"][i])
                    xp = p["sh"] * px
                    got = xp * (1 - _cost_leg(p["adv"], xp, cost_off))
                    cash += got; p["proceeds"] += got; p["stt"] += xp * STT_PCT
                    r_rest = (px - p["en"]) / p["risk0"]
                    if scaled_exit:
                        R = p["realized_r"] + p["frac_left"] * r_rest
                    else:
                        R = 0.5 * 2.0 + 0.5 * r_rest if p["half_done"] else r_rest
                    rs = "ca_pending_confirmation"
                    T.append(dict(R=R, reason=rs, held=p["weeks"], half=p["half_done"]))
                    if "rec" in p:
                        p["rec"].update(exit_date=d, exit_px=round(px, 2), reason=rs, held_weeks=p["weeks"],
                                        R=round(float(R), 3),
                                        net_pnl=round(float(p["proceeds"] - p["cash_out"]), 2),
                                        stt_paid=round(float(p["stt"]), 2), ca_hold=dict(p["ca_hold"]))
                        log_fills and _emit(t, p, "exit", date=d, price=px, fraction=p.get("frac_left"),
                                            reason="exit")
                        ledger.append(p["rec"])
                    if event_log is not None:
                        _emit(t, p, "ca_hold_exit", date=d, price=px, reason=rs)
                    del op[t]
                continue
            # ADD ON STRENGTH fill (see the scaled-exit weekly block): buy add_frac of the ORIGINAL rupee
            # risk at this open, against the current stop, inside the live per-name notional cap and the
            # cash on hand. The added shares join sh0, so later tranches sell them in proportion. The
            # ledger's plan R keeps the original unit; NAV and net_pnl carry the add. Off => never set.
            if p.pop("pending_add", False) and p["pending"] is None:
                _apx = float(s["o"][i])
                if _apx > p["stop"]:
                    _ash = scaled_exit.get("add_frac", 0.5) * p["sh0"] * p["risk0"] / (_apx - p["stop"])
                    if max_notional_pct is not None:
                        _ash = min(_ash, max(0.0, (_EQ0 if uncapped else eq) * max_notional_pct / _apx - p["sh"]))
                    if whole_shares:
                        _ash = float(math.floor(_ash + 1e-9))
                    _acost = _ash * _apx * (1 + _cost_leg(p["adv"], _ash * _apx, cost_off))
                    if _ash > 0 and (uncapped or _acost <= cash):
                        cash -= _acost
                        p["sh"] += _ash; p["sh0"] += _ash
                        p["cash_out"] += _acost; p["stt"] += _ash * _apx * STT_PCT
                        _emit(t, p, "add", date=d, price=_apx, fraction=_ash, reason="add_at_r")
            if p["pending"] is not None:
                act, rs = p["pending"]
                # CIRCUIT-LOCK REALISM (IDEA-33, owner 2026-12-06): OFF (None) for this existing engine, so
                # the golden master is byte-identical. lock_exit(t, d, act, rs) -> True defers a queued exit
                # off a lower-locked session to the first session that trades above the band
                # (nq/engine/circuit_lock.py; diagnostics/research/2026-12_circuit_lock). Entries use the
                # existing pretrade_refusal hook (circuit_lock.EntryRefusal refuses an upper-locked open).
                if lock_exit is not None and lock_exit(t, d, act, rs):
                    continue
                px = s["o"][i]
                if act == "half":
                    half = _wsh(p["sh0"] * 0.5); hp = half * px
                    got = hp * (1 - _cost_leg(p["adv"], hp, cost_off))
                    cash += got; p["proceeds"] += got
                    p["sh"] -= half; p["half_done"] = True
                    p["stt"] += hp * STT_PCT; p["pending"] = None
                    if "rec" in p:
                        p["rec"].update(half_date=d, half_px=round(float(px), 2))
                elif act == "part":
                    # OWNER 2026-07-16 scaled PATTERN tranche: book a FRACTION at next Monday open (a
                    # weekly-close decision, e.g. a blow-off exhaustion bar), realize its R at the actual
                    # fill, and KEEP the position open for the remaining runner. Partial-exit sibling of
                    # the intraweek tp1/tp2 tranches; only fires when scaled_exit carries pattern_frac.
                    _pf = p.pop("pending_frac", 0.0)
                    _shx = min(_wsh(p["sh0"] * _pf), p["sh"])
                    if _shx > 0:
                        _xp = _shx * px
                        _got = _xp * (1 - _cost_leg(p["adv"], _xp, cost_off))
                        cash += _got; p["proceeds"] += _got; p["stt"] += _xp * STT_PCT
                        p["sh"] -= _shx
                        _w = (_shx / p["sh0"] if whole_shares else _pf) * p.get("ca_scale", 1.0)   # B′: shares now carry r of the value
                        p["realized_r"] += _w * (px - p["en"]) / p["risk0"]
                        p["frac_left"] = max(p["frac_left"] - _w, 0.0)
                        p["half_done"] = True
                        _emit(t, p, "partial_book", date=d, price=px, fraction=_w,
                              reason="pattern_frac")
                    p["pending"] = None
                else:
                    xp = p["sh"] * px
                    got = xp * (1 - _cost_leg(p["adv"], xp, cost_off))
                    cash += got; p["proceeds"] += got
                    p["stt"] += xp * STT_PCT
                    r_rest = (px - p["en"]) / p["risk0"]
                    if scaled_exit:
                        R = p["realized_r"] + p["frac_left"] * r_rest   # 60%@2R + 20%@3R + runner
                    else:
                        R = 0.5 * 2.0 + 0.5 * r_rest if p["half_done"] else r_rest
                    T.append(dict(R=R, reason=rs, held=p["weeks"], half=p["half_done"]))
                    if "rec" in p:
                        p["rec"].update(exit_date=d, exit_px=round(float(px), 2), reason=rs,
                                        held_weeks=p["weeks"], R=round(float(R), 3),
                                        net_pnl=round(float(p["proceeds"] - p["cash_out"]), 2),
                                        stt_paid=round(float(p["stt"]), 2))
                        log_fills and _emit(t, p, "exit", date=d, price=px, fraction=p.get("frac_left"), reason="exit")
                        ledger.append(p["rec"])
                    del op[t]
                    continue
            # forensic lever 2b: book the +2R half at a RESTING LIMIT the day the intraweek HIGH crosses
            # 2R (not the weekly close), capturing gains that spike through 2R then close below (e.g.
            # TRIVENI H512 vs target 495). Off (tp_on_high=False) => byte-identical.
            if tp_on_high and p["pending"] is None and not p["half_done"] and s["h"][i] >= p["tp2"]:
                px = p["tp2"]
                half = _wsh(p["sh0"] * 0.5); hp = half * px
                got = hp * (1 - _cost_leg(p["adv"], hp, cost_off))
                cash += got; p["proceeds"] += got
                p["sh"] -= half; p["half_done"] = True
                p["stt"] += hp * STT_PCT
                if "rec" in p:
                    p["rec"].update(half_date=d, half_px=round(float(px), 2))
            # forensic lever: early-MAE cut — winners work immediately (median 1st-2wk MAE −3.9%) while
            # losers dig deep (−8.3%); cut a position that draws down > early_cut_pct% within the first
            # early_cut_weeks weeks (frees the slot for a fresh runner). Off (early_cut_pct=0) => byte-identical.
            if (early_cut_pct and p["pending"] is None and not p["half_done"]
                    and p["weeks"] <= early_cut_weeks):
                lvl = p["en"] * (1 - early_cut_pct / 100.0)
                if s["l"][i] <= lvl:
                    px = min(s["o"][i], lvl)
                    xp = p["sh"] * px
                    got = xp * (1 - _cost_leg(p["adv"], xp, cost_off))
                    cash += got; p["proceeds"] += got; p["stt"] += xp * STT_PCT
                    R = (px - p["en"]) / p["risk0"]
                    T.append(dict(R=R, reason="earlycut", held=p["weeks"], half=False))
                    if "rec" in p:
                        p["rec"].update(exit_date=d, exit_px=round(float(px), 2), reason="earlycut",
                                        held_weeks=p["weeks"], R=round(float(R), 3),
                                        net_pnl=round(float(p["proceeds"] - p["cash_out"]), 2),
                                        stt_paid=round(float(p["stt"]), 2))
                        log_fills and _emit(t, p, "exit", date=d, price=px, fraction=p.get("frac_left"), reason="exit")
                        ledger.append(p["rec"])
                    del op[t]; continue
            # OWNER HARD STOP (2026-07-16): a REAL standing stop order. The engine's default checks the
            # stop only at the WEEKLY CLOSE and fills the next Monday open, which is why losses routinely
            # blow past 1R (KAYNES booked -2.03R when a hard stop at 5405 would have filled ~5405 on Dec 3).
            # Here the stop is live on every DAILY bar: fill AT the stop (face value) when the session trades
            # through it, or at the OPEN when the session GAPS below it (you cannot get a price the market
            # jumped past). Priority over the targets when both could trigger in one session (intraday order
            # is unknowable -> take the pessimistic branch). hard_stop=False => byte-identical.
            if hard_stop and p["pending"] is None:
                _op = s["o"][i]
                _hit = _op if _op < p["stop"] else (p["stop"] if s["l"][i] <= p["stop"] else None)
                if _hit is not None:
                    _xp = p["sh"] * _hit
                    _got = _xp * (1 - _cost_leg(p["adv"], _xp, cost_off))
                    cash += _got; p["proceeds"] += _got; p["stt"] += _xp * STT_PCT
                    _rr = (_hit - p["en"]) / p["risk0"]
                    if scaled_exit:
                        _R = p["realized_r"] + p["frac_left"] * _rr
                    else:
                        _R = 0.5 * 2.0 + 0.5 * _rr if p["half_done"] else _rr
                    _rsn = "hardstop_gap" if _op < p["stop"] else "hardstop"
                    T.append(dict(R=_R, reason=_rsn, held=p["weeks"], half=p["half_done"]))
                    if "rec" in p:
                        p["rec"].update(exit_date=d, exit_px=round(float(_hit), 2), reason=_rsn,
                                        held_weeks=p["weeks"], R=round(float(_R), 3),
                                        net_pnl=round(float(p["proceeds"] - p["cash_out"]), 2),
                                        stt_paid=round(float(p["stt"]), 2))
                        log_fills and _emit(t, p, "exit", date=d, price=_hit, fraction=p.get("frac_left"), reason="exit")
                        ledger.append(p["rec"])
                    del op[t]; continue

            # DISASTER-FLOOR STOP (pre-reg 0109, cohort forensic 2026-07-27): a standing intraday
            # catastrophe order at entry-stop x (1 - disaster_floor_pct), FIXED at entry (a broker GTT).
            # Unlike hard_stop (KILLED 0105: whipsaws the shallow intra-week piercings that recover — 14
            # winners / 34.6R), the deep floor is pure-asymmetric in-sample: at 0.10 ZERO winners in 9y
            # pierced it while 21 catastrophe losers (JSL-class grinds) did. Fill at the floor, or at the
            # open on a gap-through. 0.0 (default) => byte-identical to the 0094 run of record.
            if disaster_floor_pct and p["pending"] is None:
                _fl = p.get("floor0", p["stop"] * (1.0 - disaster_floor_pct))
                p["floor0"] = _fl
                _op = s["o"][i]
                _hit = _op if _op < _fl else (_fl if s["l"][i] <= _fl else None)
                if _hit is not None:
                    _xp = p["sh"] * _hit
                    _got = _xp * (1 - _cost_leg(p["adv"], _xp, cost_off))
                    cash += _got; p["proceeds"] += _got; p["stt"] += _xp * STT_PCT
                    _rr = (_hit - p["en"]) / p["risk0"]
                    if scaled_exit:
                        _R = p["realized_r"] + p["frac_left"] * _rr
                    else:
                        _R = 0.5 * 2.0 + 0.5 * _rr if p["half_done"] else _rr
                    _rsn = "disaster_gap" if _op < _fl else "disaster"
                    T.append(dict(R=_R, reason=_rsn, held=p["weeks"], half=p["half_done"]))
                    if "rec" in p:
                        p["rec"].update(exit_date=d, exit_px=round(float(_hit), 2), reason=_rsn,
                                        held_weeks=p["weeks"], R=round(float(_R), 3),
                                        net_pnl=round(float(p["proceeds"] - p["cash_out"]), 2),
                                        stt_paid=round(float(p["stt"]), 2))
                        log_fills and _emit(t, p, "exit", date=d, price=_hit, fraction=p.get("frac_left"), reason="exit")
                        ledger.append(p["rec"])
                    del op[t]; continue

            # OWNER SCALED EXIT (2026-07-16): 60% @2R + 20% @3R as RESTING LIMITS (fill AT the target,
            # intraweek — a real broker order), then a 20% RUNNER held until a weekly close below the 44w
            # SMA. Replaces the P2 trend-following exit entirely. scaled_exit=None => byte-identical.
            if scaled_exit and p["pending"] is None:
                for _tag, _rk, _fk in (("t1_done", "tp1_r", "tp1_frac"), ("t2_done", "tp2_r", "tp2_frac")):
                    if p[_tag]:
                        continue
                    if _tag == "t2_done" and not p["t1_done"]:
                        break                                   # tiers book in order
                    _lvl = p["en"] + scaled_exit[_rk] * p["risk0"]
                    if s["h"][i] < _lvl:
                        break
                    _f = scaled_exit[_fk]
                    _shx = min(_wsh(p["sh0"] * _f), p["sh"])
                    if _shx <= 0:
                        p[_tag] = True; continue
                    _xp = _shx * _lvl
                    _got = _xp * (1 - _cost_leg(p["adv"], _xp, cost_off))
                    cash += _got; p["proceeds"] += _got; p["stt"] += _xp * STT_PCT
                    p["sh"] -= _shx
                    _w = (_shx / p["sh0"] if whole_shares else _f) * p.get("ca_scale", 1.0)   # B′: shares now carry r of the value
                    p["realized_r"] += _w * scaled_exit[_rk]
                    p["frac_left"] = max(p["frac_left"] - _w, 0.0)
                    p[_tag] = True
                    p["half_done"] = True                       # informational (cards/ledger)
                    if "rec" in p and _tag == "t1_done":
                        p["rec"].update(half_date=d, half_px=round(float(_lvl), 2))
                    _emit(t, p, "partial_book", date=d, price=_lvl, fraction=_w, reason=_tag)
                # OWNER 2026-07-16: runner_cap_r — a profit cap on the remaining runner. Once the
                # intraweek high reaches runner_cap_r x R (e.g. 6R), book ALL remaining shares at that
                # level (resting limit). Caps the lottery-ticket runner so a monster is banked, not given
                # back. Absent key => 0.0 => no cap (runner rides to the SMA break). Runs AFTER the
                # tp1/tp2 tranches so it only ever touches frac_left.
                _cap_r = scaled_exit.get("runner_cap_r", 0.0)
                if _cap_r and p["pending"] is None and p["frac_left"] > 1e-9 and p["sh"] > 0:
                    _clvl = p["en"] + _cap_r * p["risk0"]
                    if s["h"][i] >= _clvl:
                        _xp = p["sh"] * _clvl
                        _got = _xp * (1 - _cost_leg(p["adv"], _xp, cost_off))
                        cash += _got; p["proceeds"] += _got; p["stt"] += _xp * STT_PCT
                        _capfrac = p["frac_left"]
                        p["realized_r"] += p["frac_left"] * _cap_r
                        p["frac_left"] = 0.0; p["sh"] = 0.0
                        _emit(t, p, "partial_book", date=d, price=_clvl, fraction=_capfrac,
                              reason="runner_cap_r")
                if p["frac_left"] <= 1e-9 or p["sh"] <= 0:      # fully out on targets alone
                    T.append(dict(R=p["realized_r"], reason="targets", held=p["weeks"], half=True))
                    if "rec" in p:
                        p["rec"].update(exit_date=d, exit_px=round(float(p["en"] + scaled_exit["tp2_r"] * p["risk0"]), 2),
                                        reason="targets", held_weeks=p["weeks"], R=round(float(p["realized_r"]), 3),
                                        net_pnl=round(float(p["proceeds"] - p["cash_out"]), 2),
                                        stt_paid=round(float(p["stt"]), 2))
                        log_fills and _emit(t, p, "exit", date=d, price=p["en"] + scaled_exit["tp2_r"] * p["risk0"], fraction=p.get("frac_left"), reason="exit")
                        ledger.append(p["rec"])
                    del op[t]; continue

            if ca_hold_drop and "ca_view" not in p and "ca_hold" not in p:
                _had_hold = "ca_hold" in p
                _ca_hold_check(p, t, s, i, d, "close", ca_hold_drop, _ca_reviewed, _ca_entry)
                if event_log is not None and not _had_hold and "ca_hold" in p:
                    _emit(t, p, "halt", date=d, price=p["ca_hold"]["price"],
                          reason=f'ca_hold_close_{p["ca_hold"]["move_pct"]}pct')
                if "ca_hold" in p:
                    continue
            if i in s["weekend"]:
                p["weeks"] += 1
                wc = s["c"][i]
                if scaled_exit:
                    # Weekly decisions for the scaled book: hard stop, the PATTERN tranche (blow-off
                    # exhaustion), and the runner's SMA break.
                    # OWNER 2026-07-16: runner_sma_buffer lets the runner ride THROUGH SMA touches — exit
                    # only on a weekly close below wsma*(1-buffer). Absent key => 0.0 => at-SMA break.
                    # OWNER 2026-07-16: pattern_frac books a middle tranche on the BLOW-OFF pattern (a new
                    # high closing in its lower third once MFE>=pattern_arm_r — the validated topping tell,
                    # the one 'pattern' with exit value here; the zoo entry detectors are IC~0, 0079). So a
                    # 40/40/20 book = 40% @2R (intraweek tp1) + 40% on the blow-off pattern + 20% runner to
                    # the 44w SMA. Absent key => 0.0 => no pattern tranche.
                    _buf = scaled_exit.get("runner_sma_buffer", 0.0)
                    _pf = scaled_exit.get("pattern_frac", 0.0)
                    _parm = scaled_exit.get("pattern_arm_r", 2.5)
                    _third = scaled_exit.get("pattern_third", 0.34)
                    p["pk"] = max(p.get("pk", p["en"]), s["h"][i])
                    _mfe_r = (p["pk"] - p["en"]) / p["risk0"] if p["risk0"] > 0 else 0.0
                    _wk = s.get("wk_hlc", {}).get(i)
                    # 0148 (2026-10-13): the GIVEBACK RATCHET on the scaled book. The global `lockin_mfe`
                    # lever below never reaches this branch (the `continue` ends it), so the ratchet had
                    # never been measured on the live exit. Once MFE (peak high, initial risk) reaches
                    # lockin_mfe R, the stop rises to entry + lockin_at R and fires on the SAME weekly-close
                    # convention as the base stop. Absent key => 0.0 => byte-identical. Research lever only.
                    # RATCHET PEAK (2026-11-13 explore): `pk` above is the max of week-END-session highs, so a
                    # week that touched +1R mid-week and closed lower never arms the ratchet. A trader moving a
                    # stop sees the week's full high. ratchet_peak="week_high" arms the lockin/ladder from the
                    # max weekly high instead. Read only by the two ratchets below. Absent key => byte-identical.
                    _mfe_rk = _mfe_r
                    if scaled_exit.get("ratchet_peak") == "week_high" and _wk is not None and p["risk0"] > 0:
                        _mfe_rk = (max(p.get("pk_wh", 0.0), _wk[0], p["pk"]) - p["en"]) / p["risk0"]
                    _lk = scaled_exit.get("lockin_mfe", 0.0)
                    if _lk and _mfe_rk >= _lk:
                        _sb = p["stop"]
                        p["stop"] = max(p["stop"], p["en"] + scaled_exit.get("lockin_at", 1.5) * p["risk0"])
                        if p["stop"] != _sb:
                            _emit(t, p, "stop_ratchet", date=d, stop_before=_sb,
                                  stop_after=p["stop"], reason="lockin_at")
                    # STOP LADDER (2026-11-03, giveback explore): several (mfe_r, at_r) steps, e.g.
                    # ((1.0, 0.0), (2.0, 1.0)) = breakeven once +1R, entry +1R once +2R. Same peak and
                    # weekly-close trigger as the single ratchet above. Absent key => byte-identical.
                    for _lm, _la in scaled_exit.get("lockin_ladder", ()):
                        if _mfe_rk >= _lm:
                            _sb = p["stop"]
                            p["stop"] = max(p["stop"], p["en"] + _la * p["risk0"])
                            if p["stop"] != _sb:
                                _emit(t, p, "stop_ratchet", date=d, stop_before=_sb,
                                      stop_after=p["stop"], reason="lockin_ladder")
                    if wc <= p["stop"]:
                        p["pending"] = ("full", "stop" + ("_part" if p["t1_done"] or p.get("pt_done") else ""))
                    elif (_pf and not p.get("pt_done") and _wk is not None and _mfe_r >= _parm
                          and (_wk[0] - _wk[1]) > 0 and _wk[0] >= p.get("pk_wh", 0.0)
                          and (_wk[2] - _wk[1]) < _third * (_wk[0] - _wk[1])):
                        p["pending"] = ("part", "pattern"); p["pending_frac"] = _pf; p["pt_done"] = True
                    else:
                        _sm = s.get("wsma_at", {}).get(i, float("nan"))
                        if _sm == _sm and wc < _sm * (1.0 - _buf):
                            p["pending"] = ("full", "sma_break")
                    # ADD ON STRENGTH (2026-11-13 explore): once a Friday close is at or above entry +
                    # add_at_r R, with no exit queued and no tranche booked yet, queue ONE add for the next
                    # open. Sized at add_frac of the original rupee risk; filled below. Absent key =>
                    # byte-identical. Research lever only.
                    _ar = scaled_exit.get("add_at_r", 0.0)
                    if (_ar and p["pending"] is None and not p.get("add_done") and not p["t1_done"]
                            and not p.get("pt_done") and wc >= p["en"] + _ar * p["risk0"]):
                        p["pending_add"] = True
                        p["add_done"] = True
                    if _wk is not None:
                        p["pk_wh"] = max(p.get("pk_wh", 0.0), _wk[0])
                    continue
                # CONTEXT-ROUTER: resolve this position's exit params by its setup origin. Stage-3 showed
                # each branch wants a different exit (touch -> P2 book+blowoff; box -> let-run). Absent key
                # falls back to the global arg; exit_by_origin=None (default) => the global args exactly
                # => byte-identical to the frozen run.
                _eo = exit_by_origin.get(p.get("origin", 0)) if exit_by_origin else None
                _blow = _eo.get("blowoff_arm_r", blowoff_arm_r) if _eo else blowoff_arm_r
                _wk20p = _eo.get("wk20_trail_pct", wk20_trail_pct) if _eo else wk20_trail_pct
                _ntc = _eo.get("no_time_cap", no_time_cap) if _eo else no_time_cap
                # PHASE-2 exit lever: lock-in ratchet — once a trade's intraweek MFE reaches lockin_mfe R, raise
                # the stop to lock in lockin_at R (attacks the giveback: trades peak at 2R+ then drift to the
                # 13wk cap at ~1R). off (lockin_mfe=0) => no ratchet.
                if lockin_mfe and p["weeks"] >= 1:
                    _mfe_r = (s["h"][i] - p["en"]) / p["risk0"] if p["risk0"] > 0 else 0.0
                    if _mfe_r >= lockin_mfe:
                        _sb = p["stop"]
                        p["stop"] = max(p["stop"], p["en"] + lockin_at * p["risk0"])
                        if p["stop"] != _sb:
                            _emit(t, p, "stop_ratchet", date=d, stop_before=_sb,
                                  stop_after=p["stop"], reason="lockin_at")
                # PHASE-2 exit lever: CHANDELIER — a peak-based trailing stop (highest high since entry ×
                # (1-chand_pct)), engaged once MFE ≥ chand_after_r R. Trails the PEAK (not an MA), so it protects
                # the giveback from the high-water mark. off (chand_pct=0) => byte-identical.
                if chand_pct and p["weeks"] >= 1:
                    p["peak_h"] = max(p.get("peak_h", p["en"]), s["h"][i])
                    _mfe_r = (p["peak_h"] - p["en"]) / p["risk0"] if p["risk0"] > 0 else 0.0
                    if _mfe_r >= chand_after_r:
                        _sb = p["stop"]
                        p["stop"] = max(p["stop"], p["peak_h"] * (1 - chand_pct))
                        if p["stop"] != _sb:
                            _emit(t, p, "stop_ratchet", date=d, stop_before=_sb,
                                  stop_after=p["stop"], reason="chandelier")
                if wc <= p["stop"]:
                    p["pending"] = ("full", "stop" + ("_half" if p["half_done"] else ""))
                # PHASE-2 exit lever: SOFT STOP — cut on a trend break (weekly close < 20d-SMA×(1-soft_stop_pct))
                # BEFORE the hard stop is hit, to trim the −1.32R stop-outs. off (0) => byte-identical.
                elif soft_stop_pct and wc < s["ema20"][i] * (1 - soft_stop_pct):
                    p["pending"] = ("full", "soft" + ("_half" if p["half_done"] else ""))
                elif not p["half_done"] and wc >= p["tp2"]:
                    p["pending"] = ("half", "half")
                # PHASE-2 exit lever: trail_always applies the 20SMA*(1-TRAIL_PCT) trail even BEFORE the 2R half
                # books (after trail_after weeks) — the base engine has NO trail until 2R, so a trade that runs
                # to ~1.8R MFE but never hits 2R rides the 13wk cap and gives it all back. off => byte-identical.
                elif p["half_done"] or (trail_always and p["weeks"] >= trail_after):
                    _tb = p["trail"]
                    p["trail"] = max(p["trail"], s["ema20"][i] * (1 - TRAIL_PCT))
                    if p["trail"] != _tb:
                        _emit(t, p, "trail_update", date=d, stop_before=_tb,
                              stop_after=p["trail"], reason="sma20_trail")
                    if wc < p["trail"]:
                        p["pending"] = ("full", "trail")
                # PHASE-2 AI-derived exit (exit forensic): the giveback tell is a blow-off then LOWER weekly
                # closes while still above the loose trail; the bigger leak is the 13wk cap severing live trends.
                # lh_arm_r>0: once MFE ≥ lh_arm_r R, exit on lh_n consecutive LOWER weekly closes (the topping
                # tell) — lets winners run but cuts the round-trip. trendhold_pct: also exit if close < 20SMA×
                # (1-trendhold_pct) once up ≥2R (confirmed trend break). no_time_cap: drop the 13wk clock (52wk
                # backstop) so trend-intact winners run. All off => byte-identical.
                p["pk"] = max(p.get("pk", p["en"]), s["h"][i])
                _mfe_r = (p["pk"] - p["en"]) / p["risk0"] if p["risk0"] > 0 else 0.0
                if p["pending"] is None and lh_arm_r and _mfe_r >= lh_arm_r:
                    p["lc"] = (p.get("lc", 0) + 1) if wc < p.get("prev_wc", 1e18) else 0
                    if p["lc"] >= lh_n:
                        p["pending"] = ("full", "lhexit" + ("_half" if p["half_done"] else ""))
                if p["pending"] is None and trendhold_pct and _mfe_r >= 2.0 and wc < s["ema20"][i] * (1 - trendhold_pct):
                    p["pending"] = ("full", "thold" + ("_half" if p["half_done"] else ""))
                p["prev_wc"] = wc
                # PHASE-2 VISUAL exit levers (from the chart forensic): BLOW-OFF bar exit + 20-WEEK trail.
                _wk = s.get("wk_hlc", {}).get(i)
                if _wk is not None:
                    _wH, _wL, _wC, _w20 = _wk
                    # blow-off: after MFE≥blowoff_arm_r, exit if this week made a NEW high but CLOSED in its lower
                    # third (long upper wick = momentum exhaustion — the tell on YESBANK/IOB/CENTURYPLY/QUESS).
                    if (_blow and p["pending"] is None and _mfe_r >= _blow and (_wH - _wL) > 0
                            and _wH >= p.get("pk_wh", 0.0) and (_wC - _wL) < blowoff_third * (_wH - _wL)):
                        p["pending"] = ("full", "blowoff" + ("_half" if p["half_done"] else ""))
                    p["pk_wh"] = max(p.get("pk_wh", 0.0), _wH)
                    # 20-WEEK trail (the correct reference the charts use): once up ≥2R, exit on a weekly CLOSE
                    # below the 20-week SMA × (1-pct). Slow enough to let the monsters run, catches the rollover.
                    if (_wk20p is not None and p["pending"] is None and _mfe_r >= 2.0
                            and _w20 == _w20 and _wC < _w20 * (1 - _wk20p)):
                        p["pending"] = ("full", "wk20" + ("_half" if p["half_done"] else ""))
                _cap = 52 if _ntc else (cap_weeks if cap_weeks > 0 else CAP_WEEKS)
                if p["pending"] is None and p["weeks"] >= _cap:
                    p["pending"] = ("full", "time")
        # ── activate windows, then fill candidates STRONGEST-CRS-FIRST (the 0094 change) ──
        cands = []
        for t, s in P.items():
            i = didx[t].get(d)
            if i is None:
                continue
            if t not in op and t not in orders and i in s["entry_win"]:
                # a_grade (when passed): only enter TOP-N-by-CRS signals of the setup week (Grade A).
                is_a = a_grade is None or (t, i) in a_grade
                if is_a and (mem is None or ticker_in_index_on(t, dd, mem)):
                    days, lo, hi, rk, sma_sig, _org = s["entry_win"][i]
                    # The CARD's stop (owner prod-fix 2026-12-03, `no_fill_at_or_below_stop`): the card prints
                    # entry = the signal-week close (inside the band, else the band midpoint) and stop =
                    # max(band low, entry x (1 - max_risk_pct)) (run_bhanushali_cron: signal loop, _record_stop).
                    # The band low can sit BELOW that stop (J&K Bank 2026: 145.25 < 149.75), so an in-band open can
                    # land at or below the printed stop. Read only when the guard is on.
                    _csig = float(s["c"][i - 1]) if i >= 1 else float("nan")
                    _cen = _csig if lo < _csig < hi else (lo + hi) / 2.0
                    _cst = max(lo, _cen * (1.0 - max_risk_pct)) if max_risk_pct is not None else lo
                    orders[t] = {"days": set(days), "lo": lo, "hi": hi, "rank": rk, "sma": sma_sig, "origin": _org,
                                 "card_stop": _cst,
                                 "atr": s.get("atr_at", {}).get(i, float("nan")),   # weekly ATR at the signal week
                                 # L3 conviction fill-ranking: the candidate's score, looked up at ACTIVATION
                                 # by (ticker, entry-window key) — i.e. from the completed signal week, PIT-safe.
                                 "conv": (conv_score.get((t, i), 0.0) if conv_score else 0.0)}
                    activations += 1
            o_ = orders.get(t)
            if o_ is not None and i in o_["days"] and t not in op:
                opn = s["o"][i]
                if entry_band is not None:
                    # PHASE-1 entry lever: buy NEAR the SMA, not the chased next-open. Rest a limit at
                    # SMA_signal*(1+entry_band); fill only if the week trades down to it (a pullback toward
                    # the line), at px = min(open, limit). If the open is already at/below the limit, fill at
                    # the open (it opened near the SMA). If price never reaches the limit within the entry
                    # window, entry_strict skips the trade (near-SMA-only); else falls back to the 0094 open.
                    lim = o_["sma"] * (1 + entry_band)
                    if opn <= lim:
                        cands.append((o_["rank"], t, i, opn))
                    elif s["l"][i] <= lim and o_["lo"] < lim < o_["hi"]:
                        cands.append((o_["rank"], t, i, lim))
                    elif (not entry_strict) and i == max(o_["days"]) and o_["lo"] < opn < o_["hi"]:
                        cands.append((o_["rank"], t, i, opn))     # window's last day: fallback fill at open
                elif entry_mode == "buystop":
                    # OWNER RULE-FAITHFUL LEVER C3 (chart review 2026-07-16): the taught rule is
                    # "buy Rs1 ABOVE the green candle's high" — a buy-stop, i.e. only enter if strength
                    # CONTINUES. The 0089 in-range fill enters on the next open regardless, so every
                    # reviewed trade filled BELOW the signal high (APOLLOHOSP -157.8, SOBHA -44.5) and some
                    # below the SMA (KENNAMET -1.5%). Here we fill only if the week trades through the
                    # signal high, at max(open, trigger). NOTE the known cost (pre-reg 0088): entry at the
                    # HIGH with the stop at the LOW makes the whole candle the risk (~12.8% vs ~7%).
                    # entry_mode="in_range" (default) => byte-identical.
                    _trig = o_["hi"] * (1.0 + buystop_buffer)
                    if s["h"][i] >= _trig:
                        _px = max(opn, _trig)
                        if (ext_cap is not None and (not ext_cap_touch_only or o_.get("origin", 0) == 0)
                                and _px > o_["sma"] * (1 + ext_cap)):
                            continue
                        if (ext_floor is not None and o_["sma"] > 0
                                and _px <= o_["sma"] * (1 + ext_floor)):
                            continue
                        cands.append((o_["rank"], t, i, _px))
                elif o_["lo"] < opn < o_["hi"]:
                    # NO FILL AT OR BELOW THE STOP (prod-fix, owner 2026-12-03; False => byte-identical). An open at
                    # or below the card's stop is a position that starts already stopped out: refuse it ("Not filled:
                    # open at or below stop"). The order stays live, so a later session of the window may still fill.
                    if no_fill_at_or_below_stop and opn <= o_["card_stop"]:
                        continue
                    # RESEARCH LEVER min_rr_at_fill (2026-11-02): skip a fill whose reward:risk at the OPEN is
                    # below the floor, against the target of the INITIAL signal geometry (see `_fill_rr`). Runs
                    # BEFORE the ext_cap test. None => never entered => byte-identical.
                    if (min_rr_at_fill is not None
                            and _fill_rr(s, o_, opn, scaled_exit, max_risk_pct, stop_atr_mult, stop_widen_pct)
                            < min_rr_at_fill):
                        continue
                    # PHASE-1 entry lever: fill-time extension cap. The 20%+ blow-off fills are near-dead
                    # money (per-trade 47-51% win, ~0R) while <10% fires win 87%; skip a fill whose OPEN is
                    # > ext_cap over the signal-week SMA (PIT-safe: the open is observed before we buy).
                    # ext_cap_touch_only: apply the cap ONLY to touch-origin fills (origin 0) — the box/S/R
                    # breakouts are EXTENDED by nature (that IS their edge), so a <5% cap must not touch them.
                    if (ext_cap is not None and (not ext_cap_touch_only or o_.get("origin", 0) == 0)
                            and opn > o_["sma"] * (1 + ext_cap)):
                        continue
                    # OWNER GUARD (chart review 2026-07-16): the signal requires close>SMA, but the
                    # in-range fill (0089) can still land BELOW the line if the entry week opens down
                    # through it (e.g. KENNAMET -1.5%, NAVA -1.8%) — buying a name that has already
                    # broken back under support. ext_floor skips those fills. None => byte-identical.
                    if (ext_floor is not None and o_["sma"] > 0
                            and opn <= o_["sma"] * (1 + ext_floor)):
                        continue
                    cands.append((o_["rank"], t, i, opn))
        # vol-target de-gross (pre-reg 0095): scale the sizing equity by the shared O-009 scalar,
        # computed from PRIOR-day book returns only. Off (vol_target=None) => scl==1.0 => sizing_eq==eq.
        if vol_target and len(eq_hist) >= 2:
            eh = np.asarray(eq_hist, dtype=float)
            scl = vol_target_scalar(np.diff(eh) / eh[:-1], target_annual=vt_ann, floor=vt_floor, window=vt_win)
        else:
            scl = 1.0
        # Uncapped ledger sizes off a FIXED equity so every signal fills at a sane size even though
        # `eq`/cash go meaningless (NAV is ignored there); per-trade R/return are size-independent.
        sizing_eq = (_EQ0 if uncapped else eq) * scl
        # PHASE-1 entry lever: fill PRIORITY under the capital cap. Default 'crs' = strongest-CRS-first (the
        # 0094 run of record). 'near_sma' fills the candidate CLOSEST to the SMA first (lower extension = the
        # 90%-win 5–10% bucket) so scarce capital funds the higher-quality near-SMA fires before the extended
        # ones. Trade SET is unchanged (no trades dropped); only order under the cap changes. 'crs' => identical.
        if fill_order == "near_sma":
            _key = lambda x: (orders[x[1]]["sma"] and x[3] / orders[x[1]]["sma"], x[1])   # ascending extension
        elif fill_order == "conviction":
            # L3: fund the highest-CONVICTION candidate first (a trained multi-feature score) instead of
            # the strongest CRS. The book funds only ~2.6% of activated signals, so WHO gets the scarce
            # cash is the dominant decision. Trade SET is unchanged (nothing added/dropped) — only order.
            _key = lambda x: (-orders[x[1]].get("conv", 0.0), x[1])
        else:
            _key = lambda x: (-x[0], x[1])                                                # descending CRS distance
        _risk = RISK if risk_pct is None else risk_pct         # PHASE-3 sizing: per-trade risk (default 2%)
        for rk, t, i, opn in sorted(cands, key=_key):
            o_ = orders.get(t)
            if o_ is None or t in op:
                continue
            if max_positions and len(op) >= max_positions:     # PHASE-3 sizing: hard concurrent-position cap
                break
            # LIVE PRE-TRADE REFUSALS (owner-approved live change 2026-12-02, `live_pretrade_refusal` in
            # models/bhanushali_weekly/config.json; nq.data.surveillance.PretradeRefusal): no new entry under GSM, long-
            # term ASM stage >= II or in the trade-to-trade segment, and no fill on a session that opens locked at the
            # upper price limit. Sessions before the effective date are never refused; missing data fails OPEN. The
            # order stays live, so a later session in the window may still fill. None (default) => byte-identical.
            if pretrade_refusal is not None and pretrade_refusal.reason(t, d, P[t], i):
                continue
            s = P[t]
            en = opn; st = o_["lo"]
            # OWNER SPEC 2026-07-16 — ATR stop. The taught buy-stop (entry at the signal HIGH, stop at the
            # signal LOW) makes the WHOLE candle the risk (~12.8%), which is precisely why pre-reg 0088
            # died: position size halves and the R-multiple collapses. stop_atr_mult replaces the candle
            # low with entry - mult x weekly ATR, so the risk width is preserved (1.0x ~= 7.8% ~= today's
            # 7.1%) and 0088's failure cause is neutralised. None => the taught low => byte-identical.
            if stop_atr_mult:
                _atr = o_.get("atr", float("nan"))
                if _atr == _atr and _atr > 0:
                    st = en - stop_atr_mult * _atr
            # OWNER 2026-07-16: cap R. The signal-week low sits a median 14% below entry, so 2R needs a
            # ~28% gain and the taught 2R/3R targets almost never fire (exit mix was sma_break 76%).
            # max_risk_pct raises the stop to entry*(1-max_risk_pct) when the candle low is further away,
            # so R is capped and 2R/3R become reachable. None => the candle low => byte-identical.
            if max_risk_pct is not None:
                st = max(st, en * (1.0 - max_risk_pct))
            # RESEARCH LEVER stop_rule (2026-12-03 measurement, never set live): "card" replaces the engine's initial
            # stop max(band low, fill x (1 - max_risk_pct)) with the card/record stop max(card stop, fill x (1 -
            # max_risk_pct)), where the card stop is max(band low, card entry x (1 - max_risk_pct)) and the card entry
            # is the signal-week close if inside the band, else the band midpoint (call_metrics.stop0). Sizing, R and
            # every later stop move use this stop. "engine" (default) => byte-identical.
            if stop_rule == "card":
                st = max(o_["card_stop"], en * (1.0 - max_risk_pct)) if max_risk_pct is not None else o_["card_stop"]
            elif stop_rule != "engine":
                raise ValueError(f"stop_rule must be 'engine' or 'card', got {stop_rule!r}")
            # WIDEN the stop stop_widen_pct further below entry (pre-reg 0106 — KILLED, kept cfg-gated for
            # reproducibility). More intra-week room (anti-whipsaw after 0105), but recedes the +2R target
            # and shrinks size -> KILL (Sharpe 1.132->0.785). 0.0 (default) => byte-identical to 0094.
            if stop_widen_pct:
                st = en - (en - st) * (1.0 + stop_widen_pct)
            # MINIMUM STOP DISTANCE (2026-11-13 explore): a floor on entry-to-stop distance, as a share of the
            # entry (min_stop_pct) and/or a multiple of the DAILY 20-session ATR before the fill (min_stop_atr20).
            # Modes (all cfg-gated; both floors 0 => byte-identical):
            #   "skip"             drop the fill when the stop is tighter than the floor
            #   "widen"            move the stop to the floor. R is then measured on the wider distance, so the
            #                      +2R / +2.5R tranche levels move out too — a stop change AND a target change
            #   "stop_only"        (2026-11-17 decomposition) move the stop to the floor but keep risk0, and so
            #                      every target and every R, exactly as live => the STOP LEVEL alone
            #   "risk_basis_only"  leave the stop where it is and measure R on the floor distance => the TARGET
            #                      DISTANCE alone
            # Note on sizing: with 2% risk, max_risk_pct 0.10 and max_notional_pct 0.20, risk sizing always asks
            # for at least 20% of equity, so the notional cap binds on essentially every live position (measured
            # 2026-11-17: median weight 0.200). A wider stop therefore does NOT shrink the position. The two
            # decomposition modes are research-only and are never set live.
            _r0 = 0.0        # a risk basis that differs from (entry - stop): the decomposition modes only
            if min_stop_pct or min_stop_atr20:
                _floor = min_stop_pct * en
                if min_stop_atr20 and i >= 21:
                    _h = np.asarray(s["h"][i - 20:i], dtype=float)
                    _l = np.asarray(s["l"][i - 20:i], dtype=float)
                    _pc = np.asarray(s["c"][i - 21:i - 1], dtype=float)
                    _tr = np.maximum(_h - _l, np.maximum(np.abs(_h - _pc), np.abs(_l - _pc)))
                    _floor = max(_floor, min_stop_atr20 * float(_tr.mean()))
                if en - st < _floor:
                    if min_stop_mode == "widen":
                        st = en - _floor
                    elif min_stop_mode == "stop_only":
                        _r0, st = en - st, en - _floor
                    elif min_stop_mode == "risk_basis_only":
                        _r0 = _floor
                    else:
                        continue
            if en > st:
                sh = sizing_eq * _risk / (en - st)
                # OWNER 2026-07-16: hard cap on capital per name. Risk-sizing alone puts 2%/5% = 40% of the
                # book into one name once R is capped at 5%; this bounds any single position at
                # max_notional_pct of the sizing equity (so effective per-trade risk falls below _risk when
                # the stop is tight). None => uncapped => byte-identical.
                if max_notional_pct is not None and en > 0:
                    sh = min(sh, sizing_eq * max_notional_pct / en)
                # EXPOSURE THROTTLE lever (2026-11-02, problem-1 bound study): scale NEW-entry size by the ISO
                # (year, week) of the FILL date. Mapping-like (only `.get(key, default)` is called), so a
                # caller may pass a plain dict or an object that decides from its own PIT state. Existing
                # positions are never touched; 0.0 skips the fill and the freed cash stays in cash.
                # None (default) => no scaling => byte-identical to the 0094 run of record.
                if entry_size_scale_by_week is not None:
                    _iso_fill = pd.Timestamp(d).isocalendar()
                    sh *= float(entry_size_scale_by_week.get((int(_iso_fill[0]), int(_iso_fill[1])), 1.0))
                if whole_shares:
                    sh = float(math.floor(sh + 1e-9))      # whole shares only; a name worth > the risk budget rounds to 0
                    if sh <= 0:
                        continue                           # cannot buy even one share inside the sizing: skip the fill
                notion = sh * en * (1 + _cost_leg(s["adv20"][i], sh * en, cost_off))
                if (uncapped or notion <= cash) and sh > 0:   # uncapped: fill EVERY signal (ledger mode)
                    cash -= notion
                    _risk0 = _r0 or (en - st)      # the R basis: every target, ratchet and R reads this
                    op[t] = dict(en=en, stop=st, risk0=_risk0, tp2=en + 2 * _risk0, sh=sh, sh0=sh,
                                 weeks=0, adv=s["adv20"][i], half_done=False, trail=st, pending=None,
                                 stt=sh * en * STT_PCT, cash_out=notion, proceeds=0.0,
                                 origin=int(o_.get("origin", 0)),   # CONTEXT-ROUTER: per-branch exit lookup
                                 frac_left=1.0, realized_r=0.0, t1_done=False, t2_done=False,
                                 absent_run=0, last_mark=en)        # B-1 staleness bookkeeping
                    if (demerger_events and t in demerger_events) or ca_hold_drop:
                        _ca_entry[id(op[t])] = d                     # B′ / hold: held INTO a date only if entered before it
                    if event_log is not None:
                        _ev_entry[id(op[t])] = str(pd.Timestamp(d).date())
                        # call-record accounting (owner 2026-11-29): the EXACT fill the ledger rounds to 2 dp
                        if log_fills:
                            _emit(t, op[t], "fill", date=d, price=en, fraction=1.0, stop_after=st, reason="fill",
                                  extra={"risk0": round(float(_risk0), 6), "adv20": float(s["adv20"][i])})
                    rp = sh * (en - st) / sizing_eq * 100      # risk as % of SIZING equity
                    # The notional cap legitimately UNDER-sizes (that is what a cap does), so the strict
                    # sizing invariant only applies when uncapped. Capped, risk may only be REDUCED —
                    # never exceeded. (The strict form guards the finding-0022 under-sizing bug.)
                    if max_notional_pct is None and entry_size_scale_by_week is None and not whole_shares:
                        assert _risk * 100 - 0.02 <= rp <= _risk * 100 + 0.02, f"sizing {rp:.3f}"
                    else:
                        assert rp <= _risk * 100 + 0.02, f"sizing over cap {rp:.3f}"
                    if ledger is not None:
                        op[t]["rec"] = dict(tkr=t, entry_date=d, entry=round(float(en), 2),
                                            stop0=round(float(st), 2), rank=round(float(rk), 4),
                                            half_date=None, half_px=None)
                    del orders[t]
                else:
                    skipped_cash += 1
        # window expiry (unfilled orders whose entry week ended today)
        for t in list(orders):
            i = didx[t].get(d)
            if i is not None and i == max(orders[t]["days"]):
                del orders[t]
        # NAV mark for a name with no bar today. B-1: the frozen behaviour marks it at ENTRY price
        # (carrying a suspended holding at cost, flattering NAV); with the stale gate ON it marks to
        # the LAST TRADED close. Gate OFF => `p["en"]` exactly => byte-identical.
        _marks = {t: (p["q_mark"] if "q_mark" in p and "data_quarantine" in p
                      else P[t]["c"][didx[t][d]] if d in didx[t] else _absent_mark(p))
                  for t, p in op.items()}
        mtm = sum(p["sh"] * _marks[t] for t, p in op.items())
        eq = cash + mtm
        assert uncapped or cash >= -1e-6   # uncapped mode lets cash go negative (NAV is ignored there)
        curve.append((d, eq))
        # DAILY POSITION LEDGER (2026-09-25, owner-authorised). Observation only: rows are appended
        # to a list the CALLER owns and nothing here is read back, so None (the default) is not
        # merely "off" — the engine cannot behave differently for its presence. `curve` already
        # records what the book was WORTH each day; nothing recorded what it was HOLDING, so no
        # portfolio-level question (weights, concentration, marginal risk) could be answered from a
        # committed artifact. Track P2 found that the hard way: the scaled exit sells in tranches (config P:
        # 40% at +2R, 40% on the pattern trigger armed at +2.5R, 20% runner; tp2_frac is 0.0, so
        # nothing sells at +3R) and the trade ledger carries at most one of them, so a position's share path after its first
        # tranche was unrecoverable and the study's second and third legs could not run at all.
        if position_log is not None:
            for t, p in op.items():
                px = _marks[t]
                position_log.append({"date": d, "tkr": t, "shares": p["sh"], "mark_px": px,
                                     "notional": p["sh"] * px, "marked_absent": d not in didx[t],
                                     "entry": p["en"], "stop": p["stop"], "risk0": p["risk0"],
                                     "cash": cash, "equity": eq})
        eq_hist.append(eq)
    if not return_state:                       # backtest convention: realize open positions at window end
        for t, p in op.items():
            i = len(P[t]["c"]) - 1; ex = P[t]["c"][i]
            r_rest = (ex - p["en"]) / p["risk0"]
            if scaled_exit:
                R = p["realized_r"] + p["frac_left"] * r_rest
            else:
                R = 0.5 * 2.0 + 0.5 * r_rest if p["half_done"] else r_rest
            T.append(dict(R=R, reason="eos", held=p["weeks"], half=p["half_done"]))
            if ledger is not None and "rec" in p:
                xp = p["sh"] * ex
                mark = p["proceeds"] + xp * (1 - _cost_leg(p["adv"], xp, cost_off))
                p["rec"].update(exit_date=P[t]["dates"][i], exit_px=round(float(ex), 2), reason="eos",
                                held_weeks=p["weeks"], R=round(float(R), 3),
                                net_pnl=round(float(mark - p["cash_out"]), 2),
                                stt_paid=round(float(p["stt"] + xp * STT_PCT), 2))
                log_fills and _emit(t, p, "exit", date=P[t]["dates"][i], price=ex, fraction=p.get("frac_left"), reason="exit")
                ledger.append(p["rec"])
    e = pd.Series(dict(curve)).sort_index()
    r = e.pct_change().dropna()
    empty = len(e) < 2
    yrs = (e.index[-1] - e.index[0]).days / 365.25 if not empty else 1.0
    R = np.array([x["R"] for x in T])
    reasons = pd.Series([x["reason"] for x in T]).value_counts().to_dict() if T else {}
    out = dict(curve=e, ret=r, trades=len(R), tpy=len(R) / yrs, activations=activations,
                wr=(R > 0).mean() if len(R) else float("nan"),
                expR=R.mean() if len(R) else float("nan"),
                medhold=float(np.median([x["held"] for x in T]) * 5) if T else float("nan"),
                p90hold=float(np.percentile([x["held"] for x in T], 90) * 5) if T else float("nan"),
                cagr=((e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1) if not empty else 0.0,
                sharpe=r.mean() / r.std() * np.sqrt(252) if (not empty and r.std()) else float("nan"),
                dd=(e / e.cummax() - 1).min() if not empty else 0.0,
                mult=(e.iloc[-1] / _EQ0) if not empty else 1.0,
                reasons=reasons, skipped_cash=skipped_cash)
    if return_state:
        out["open_positions"] = op
        out["active_orders"] = orders          # ticker -> {days, lo, hi, rank}
        out["cash"] = cash
        out["equity"] = float(eq)
    return out


def main() -> int:
    args = sys.argv[1:]
    print("=== pre-reg 0094: CRS-strength fill ranking (Level-0) on the live 0093+Nifty-50 book ===")
    ohlcv = corrected_universe(); mem = load_membership()
    P = prep_weekly_rank(ohlcv)
    print(f"corrected universe: {len(P)} names | rank = RS/SMA40(RS)-1, fill strongest-first | live 0093-N50 config\n")

    ledger: list = []
    net = backtest(P, mem, ledger=ledger)
    gross = backtest(P, mem, cost_off=True)
    print(_row("corrected GROSS", gross)); print(_row("corrected NET", net))
    a, b, c = _slices(net)
    print(f"    continuous-slice Sharpe: 2017-18* {a:+.2f} | 2019-21 {b:+.2f} | 2022-26 {c:+.2f}")
    print(f"    {net['trades']} trades ({net['tpy']:.0f}/yr) | win {net['wr']*100:.0f}% | exits: {net['reasons']}")
    led = pd.DataFrame(ledger)
    if len(led):
        from scipy.stats import spearmanr
        ic, pv = spearmanr(led["rank"], led["R"])
        print(f"    RANK-IC (Spearman rank vs trade R): {ic:+.3f} (p={pv:.3f}) over {len(led)} fills  <- decides Level-2")
        led["yr"] = pd.to_datetime(led["entry_date"]).dt.year
        yr = led.groupby("yr")["R"].agg(["count", "mean"])
        print("    per-year fills/meanR: " + " | ".join(f"{y} {int(x['count'])}/{x['mean']:+.2f}" for y, x in yr.iterrows()))

    arr = net["ret"].to_numpy(float)
    ci = block_bootstrap_metric(arr, sharpe_fn, block_size=DEFAULT_BLOCK, n_samples=5000, seed=12345)
    # THE CERTIFICATION COUNT IS PINNED. It used to read `cumulative_n_trials()`, which meant the run
    # of record deflated against whatever the live counter said on the day it was re-run. DSR is
    # strictly decreasing in the trial count, and that counter was reset 138 -> 0 -> 2 on 2026-08-07,
    # so re-running this unchanged printed a MORE flattering verdict than the one it was certified
    # with — and the `dsr > 0.95` gate below moved with it. A certification that improves because a
    # JSON field changed is not a certification.
    #
    # All three counts are reported, because each answers a different question and hiding any of them
    # is how the confusion started:
    #   pinned   (114) — what the certification of record was actually deflated at (prereg_swing §0)
    #   live          — the post-reset counter; what a NEW trial today would be judged at
    #   lifetime      — every trial ever run on this data. See nq.validation.dsr.lifetime_n_trials:
    #                   those trials happened, on this same 2017-2026 history, and they raised the
    #                   bar whether or not a counter records them.
    dsr = _dsr_from_bootstrap(arr, CERTIFIED_N_TRIALS, (ci.lower, ci.upper))
    dsr_live = _dsr_from_bootstrap(arr, cumulative_n_trials(), (ci.lower, ci.upper))
    dsr_life = _dsr_from_bootstrap(arr, lifetime_n_trials(), (ci.lower, ci.upper))
    calmar = net["cagr"] / abs(net["dd"]) if net["dd"] else float("nan")
    print(f"\n  NET Sharpe {net['sharpe']:+.3f} | CAGR {net['cagr']*100:+.1f}% | MaxDD {net['dd']*100:.1f}% | Calmar {calmar:.2f}")
    print(f"  bootstrap 95% CI [{ci.lower:+.3f}, {ci.upper:+.3f}]")
    print(f"  DSR @ CERTIFIED n_trials={CERTIFIED_N_TRIALS}: {dsr:.3f}   <- the gate reads this")
    print(f"      @ live n_trials={cumulative_n_trials()}: {dsr_live:.3f}"
          f"   |   @ lifetime n_trials={lifetime_n_trials()}: {dsr_life:.3f}")
    gates = {"DSR>0.95": bool(np.isfinite(dsr) and dsr > 0.95),
             "CI_low>0": bool(ci.lower > 0), "all_slices>0": bool(a > 0 and b > 0 and c > 0)}
    print("  gates:", {k: ("PASS" if v else "FAIL") for k, v in gates.items()})
    if all(gates.values()):
        verdict = "PROMOTE -> forward-wall watched sleeve"
    elif ci.lower > 0 and net["sharpe"] > 0:
        verdict = f"UNDERPOWERED (real-looking, not certified at n_trials={n_tr})"
    elif net["sharpe"] > 0:
        verdict = "UNDERPOWERED/WEAK (positive but CI straddles 0)"
    else:
        verdict = "KILL"
    print(f"  VERDICT: {verdict}")

    # same-cell reference: the live 0093-N50 (arbitrary fill), same engine family
    CRS.INDEX = ("nifty50", CRS.NIFTY50_CSV, "nifty50_close")
    ref = W89.backtest(CRS.prep_weekly_crs(ohlcv), mem)
    print(f"\n  reference 0093-N50 (arbitrary fill, same run): Sharpe {ref['sharpe']:+.3f} | CAGR {ref['cagr']*100:+.1f}% | DD {ref['dd']*100:.1f}%")
    print(f"  head-to-head: dSharpe {net['sharpe']-ref['sharpe']:+.3f} | dCAGR {(net['cagr']-ref['cagr'])*100:+.1f}pp "
          f"| dMaxDD {(net['dd']-ref['dd'])*100:+.1f}pp")

    net_err = backtest(prep_weekly_rank(ohlcv, drop_erratum=True), mem)
    print(_row("erratum-dropped NET", net_err))
    if "--ledger" in args and len(led):
        out = ROOT / "research" / "exports" / "bhanushali_weekly_rank_0094_trades.csv"
        led.drop(columns=["yr"], errors="ignore").to_csv(out, index=False)
        print(f"\n  ledger -> {out} ({len(led)} trades)")
    print("\n(run of record for pre-reg 0094; corrected universe; params frozen — no retuning.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
