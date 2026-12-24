"""The per-trade attribution ledger — the rebuild must be deterministic, and a gap must read as a gap.

Two defects this pins, both found on the collector's first run:
  * an uncovered market window silently returned **0.0%** instead of "unknown" (`window_pct`);
  * the excursion columns existed only when the price cache happened to be deep enough, so the CSV
    schema depended on the machine it ran on.

Everything else here is the contract the ledger has to keep to be worth having: a rerun is a no-op, a
reconstructed row can never read as forward evidence, and the live book's own closed trades reproduce.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import collect_attribution_ledger as C  # noqa: E402
from nq.brain import ledger as L  # noqa: E402

from frozen import redirect as _frozen_redirect  # noqa: E402
from frozen import FROZEN as _FROZEN_ROOT  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _frozen_inputs():
    """Bot-written inputs are read from the dated frozen copy (tests/frozen.py), never the live file."""
    with pytest.MonkeyPatch.context() as mp:
        _frozen_redirect(mp, C, L)
        mp.setattr(C, "ROOT", _FROZEN_ROOT)          # inline ROOT / results / archive (collect_attribution_ledger.py:266)
        yield



# --------------------------------------------------------------------------- pure functions
def test_stop_width_is_the_r_denominator():
    assert L.stop_width_pct(100.0, 90.0) == pytest.approx(10.0)
    assert L.stop_width_pct(1133.4, 1116.2) == pytest.approx(1.5176, abs=1e-4)   # the real CCL trade
    assert L.stop_width_pct(100.0, 100.0) is None and L.stop_width_pct(100.0, 110.0) is None
    assert L.stop_width_pct(None, 90.0) is None


def test_decompose_splits_a_loss_into_designed_and_beyond_the_stop():
    assert L.decompose_r(-2.32) == {"designed_r": -1.0, "beyond_stop_r": pytest.approx(-1.32),
                                    "gap_through": True}
    assert L.decompose_r(-0.93) == {"designed_r": pytest.approx(-0.93), "beyond_stop_r": 0.0,
                                    "gap_through": False}
    assert L.decompose_r(3.5)["beyond_stop_r"] == 0.0
    assert L.decompose_r(None)["designed_r"] is None


def test_the_decomposition_adds_back_to_the_realised_r():
    for r in (-4.0, -1.0001, -1.0, -0.5, 0.0, 2.7):
        d = L.decompose_r(r)
        assert d["designed_r"] + d["beyond_stop_r"] == pytest.approx(r, abs=1e-9)


def test_excursions_in_r_units():
    out = L.excursions_r([102.0, 108.0, 104.0], [99.0, 95.0, 97.0], entry=100.0, stop=90.0)
    assert out["mfe_r"] == pytest.approx(0.8) and out["mae_r"] == pytest.approx(-0.5)
    assert L.excursions_r([], [], entry=100, stop=90)["mae_r"] is None
    assert L.excursions_r([101], [99], entry=100, stop=100)["mfe_r"] is None


def test_capture_of_mfe_only_when_the_trade_went_favourable():
    assert L.capture_of_mfe(1.0, 4.0) == pytest.approx(0.25)
    assert L.capture_of_mfe(-1.0, -0.2) is None and L.capture_of_mfe(None, 3.0) is None


# --------------------------------------------------------------------------- the 0.0% bug
def test_an_uncovered_window_is_unknown_not_zero():
    """The first run reported a confident 0.0% index move for all 11 live trades, because the committed
    Nifty CSV ends before the live book starts and `asof` returned the same print at both ends."""
    idx = pd.Series([100.0, 101.0], index=pd.to_datetime(["2026-07-01", "2026-07-03"]))
    assert L.window_pct(idx, "2026-07-13", "2026-07-27") is None       # entirely past the data
    assert L.window_pct(idx, "2026-07-02", "2026-07-20") is None       # end past the data
    assert L.window_pct(idx, "2026-06-01", "2026-07-03") is None       # start before the data


def test_a_covered_window_measures_the_move():
    idx = pd.Series([100.0, 110.0, 99.0],
                    index=pd.to_datetime(["2026-07-01", "2026-07-10", "2026-07-20"]))
    assert L.window_pct(idx, "2026-07-01", "2026-07-10") == pytest.approx(10.0)
    # asof at both ends, inside coverage: 2026-07-02 walks back to the 07-01 print (100.0)
    assert L.window_pct(idx, "2026-07-02", "2026-07-20") == pytest.approx(-1.0)
    assert L.window_pct(idx, "2026-07-02", "2026-07-21") is None, "one day past the data is still uncovered"


# --------------------------------------------------------------------------- episodes
def test_a_redated_signal_is_one_trade():
    """The book re-dates a card as it recomputes; two dates within the episode window are one trade."""
    rows = {("PTCIL", "2026-08-07"): {"ticker": "PTCIL", "signal_date": "2026-08-07", "entry": 100.0,
                                      "stop": None},
            ("PTCIL", "2026-08-10"): {"ticker": "PTCIL", "signal_date": "2026-08-10", "entry": 101.0,
                                      "stop": 90.0},
            ("PTCIL", "2026-12-01"): {"ticker": "PTCIL", "signal_date": "2026-12-01", "entry": 200.0,
                                      "stop": 180.0}}
    out = L.collapse_episodes(rows, ("entry", "stop"))
    assert set(out) == {("PTCIL", "2026-08-07"), ("PTCIL", "2026-12-01")}
    merged = out[("PTCIL", "2026-08-07")]
    assert merged["entry"] == 100.0, "the first-seen entry wins"
    assert merged["stop"] == 90.0, "a later re-date may only FILL a gap"


def test_first_seen_keeps_the_card_as_issued():
    snaps = [("2026-07-04", {"signals": [{"ticker": "A", "signal_date": "2026-07-03", "stop": 90.0}]}),
             ("2026-07-11", {"signals": [{"ticker": "A", "signal_date": "2026-07-03", "stop": 97.0,
                                          "target": 130.0}]})]
    got = L.first_seen(snaps, ("stop", "target"))[("A", "2026-07-03")]
    assert got["stop"] == 90.0, "a trailed stop must not rewrite what the card said at issue"
    assert got["target"] == 130.0 and got["as_of_snapshot"] == "2026-07-04"


# --------------------------------------------------------------------------- the collector
@pytest.fixture(scope="module")
def built():
    return C.build()


def test_the_rebuild_is_deterministic(built, tmp_path):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    assert C.main(["--out", str(a)]) == 0 and C.main(["--out", str(b)]) == 0
    assert a.read_bytes() == b.read_bytes(), "a rerun must be a no-op"


def test_every_row_is_provenance_labelled_and_none_claims_to_be_forward_yet(built):
    assert set(built["provenance"]) <= {"reconstructed", "forward"}
    early = built[built["as_of_snapshot"] < C.FORWARD_FROM]
    assert (early["provenance"] == "reconstructed").all(), (
        "a row rebuilt from a snapshot written before the collector existed is a record, not forward evidence")


def test_the_schema_does_not_depend_on_how_deep_the_price_cache_is(built):
    for col in ("mae_r", "mfe_r", "capture_of_mfe", "nifty_same_window_pct", "stop_width_pct"):
        assert col in built.columns


def test_the_live_closed_trades_reproduce_their_outcome(built):
    import json
    hist = json.loads((FROZEN / "results" / "signals_history_weekly.json").read_text(encoding="utf-8"))
    closed = {h["ticker"]: h for h in hist if h.get("exit_reason")}
    rows = built[built["exit_reason"].notna()]
    assert len(rows) == len(closed), f"ledger has {len(rows)} closed trades, history has {len(closed)}"
    for _, r in rows.iterrows():
        h = closed[r["ticker"]]
        assert r["r_multiple"] == pytest.approx(h["r_multiple"])
        assert r["exit_reason"] == h["exit_reason"]


def test_the_decomposition_of_the_live_book_adds_up(built):
    rows = built[built["r_multiple"].notna()]
    assert rows["designed_r"].sum() + rows["beyond_stop_r"].sum() == pytest.approx(
        rows["r_multiple"].sum(), abs=1e-6)


def test_every_trade_has_the_denominator_its_r_is_measured_against(built):
    assert built["stop_width_pct"].notna().all()
    assert (built["stop_width_pct"] > 0).all()


def test_validate_reports_holes_and_declares_the_unfillable_ones():
    assert C.main(["--validate"]) == 0
    assert set(C.DECLARED_HOLES) >= {"judge_*", "owner_action / owner_note"}
    assert all(len(v) > 40 for v in C.DECLARED_HOLES.values()), "a declared hole costs a reason"


def test_holes_flags_a_trade_with_no_denominator():
    df = pd.DataFrame([{"entry": 100.0, "stop": np.nan, "stop_width_pct": np.nan, "exit_reason": "stop",
                        "r_multiple": -1.0, "state": "closed", "status": "HIT_STOP",
                        "width_gap_pct": np.nan}])
    assert any("stop_width_pct" in h for h in C.holes(df))
    assert C.holes(pd.DataFrame()) == ["ledger is empty — no archived signal on or after the inception"]


def test_the_collector_writes_only_under_results_and_is_not_in_the_engine():
    """The ledger reads the book; it must never be imported by anything that decides a trade."""
    src = (ROOT / "scripts" / "run_bhanushali_weekly_rank.py").read_text(encoding="utf-8")
    assert "attribution_ledger" not in src and "nq.brain" not in src
    out = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0,'.');"
                          "import nq.brain.ledger as m; print(m.__file__)"], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0


# --------------------------------------------------------------------------- the two-source defect
def test_the_engine_basis_is_the_denominator_r_was_measured_against():
    """Card stop and engine R are different objects. return%/R is the width R actually used."""
    assert L.engine_implied_width_pct(-5.37, -2.18) == pytest.approx(2.4633, abs=1e-3)   # the real CCL
    assert L.engine_implied_width_pct(-4.5, -2.32) == pytest.approx(1.9397, abs=1e-3)    # LINDEINDIA
    assert L.engine_implied_width_pct(3.0, 0.0) is None and L.engine_implied_width_pct(None, -1.0) is None
    assert L.engine_implied_width_pct(-5.0, 2.0) is None, "a negative implied width is not a width"


def test_width_gap_flags_the_disagreement_a_price_check_would_miss():
    """CCL's stop PRICES agree to ~1% while its denominator is off by 38% — stop_agreement is too blunt."""
    assert L.width_gap_pct(1.518, 2.463) == pytest.approx(38.37, abs=0.1)
    assert L.width_gap_pct(5.651, 2.661) == pytest.approx(112.4, abs=0.5)
    assert L.width_gap_pct(2.0, 2.0) == 0.0
    assert L.width_gap_pct(None, 2.0) is None and L.width_gap_pct(2.0, 0.0) is None


def test_the_ledger_carries_both_bases_and_says_which_it_used(built):
    for col in ("stop_width_pct_card", "stop_width_pct_engine", "width_gap_pct", "stop_width_basis"):
        assert col in built.columns
    # A declared-erased trade (C.ERASED_TRADES) has no engine row by definition; it is excused by name.
    closed = built[built["exit_reason"].notna() & ~built["trade_id"].isin(C.ERASED_TRADES)]
    # return%/R is the engine width only when R is a single-exit R. A scaled-exit trade that booked
    # tranches carries a tranche-weighted R while return% is the LAST exit's move, so the two can even
    # differ in sign (BAJAJ-AUTO 2026-07-13: +3.12R on a -0.44% runner exit, 2026-10-16). There the
    # width is not derivable and the card basis is the honest fallback.
    single_exit = (closed["return_pct"] * closed["r_multiple"]) > 0
    closed = closed[single_exit]
    assert (closed["stop_width_basis"] == "engine").all(), "a closed trade has an R, so it has an engine basis"
    assert closed["stop_width_pct"].equals(closed["stop_width_pct_engine"])


def test_the_known_disagreements_are_surfaced_not_silent(built):
    closed = built[built["exit_reason"].notna()]
    wide = set(closed.loc[closed["width_gap_pct"] > 5.0, "ticker"])
    # The ledger rebuilds from live archives, so new closures add rows here (M&MFIN and HINDALCO on
    # 2026-10-03). Pin the three found at build time as a floor, and that EVERY one is named in the note.
    # A name whose trade is declared erased (C.ERASED_TRADES) leaves the floor while it is erased.
    erased = {k.split(":")[0] for k in C.ERASED_TRADES}
    assert {"CCL", "HINDZINC", "3MINDIA"} - erased <= wide, f"a known disagreement went silent: {wide}"
    note = next((n for n in C.notes(built) if "disagrees with the engine" in n), None)
    assert note, "handled, but never silent: the ledger records both bases and says which one R used"
    assert all(t in note for t in wide), f"a disagreement is not named in the note: {wide}"


def test_a_card_that_never_filled_is_a_note_not_a_defect(built):
    """5 of the 46 rows are signals that were issued and never bought. They have no outcome because they
    were never trades — an alarm that fires on them is an alarm nobody reads."""
    never = built[built["state"] == "not_entered"]
    assert len(never) and never["bought_date"].isna().all() and never["exit_reason"].isna().all()
    assert any("never filled" in n for n in C.notes(built))
    assert not any("never filled" in h for h in C.holes(built))
    assert C.main(["--validate"]) == 0, "handled conditions must not keep --validate permanently red"


def test_states_partition_the_ledger(built):
    assert set(built["state"]) <= {"closed", "open", "not_entered"}
    assert (built[built["state"] == "closed"]["exit_reason"].notna()).all()
    assert (built[built["state"] == "open"]["bought_date"].notna()).all()


# ---------------------------------------------------------- the excursion fallback (A3, 2026-09-27)
def test_the_weekly_mark_fallback_reproduces_a_known_path():
    """A fixture path with hand-computable answers, so the fallback is pinned to arithmetic.

    entry 100, stop 90 -> risk 10. Path dips to 94 and peaks at 130, exits at 120:
    MAE = (94-100)/10 = -0.6, MFE = (130-100)/10 = +3.0, capture = r/MFE.
    """
    path = [100.0, 94.0, 130.0, 120.0]
    out = L.excursions_r(path, path, entry=100.0, stop=90.0)
    assert out["mae_r"] == pytest.approx(-0.6)
    assert out["mfe_r"] == pytest.approx(3.0)
    # capture_of_mfe rounds to 4dp, so compare at that precision rather than to full float
    assert L.capture_of_mfe(2.0, out["mfe_r"]) == pytest.approx(2.0 / 3.0, abs=5e-5)


def test_the_entry_belongs_in_the_path():
    """Without the entry print, a trade that only ever went up reports no MAE at all — and 0.0 is the
    truthful MAE there, not a missing measurement."""
    without = L.excursions_r([110.0, 130.0], [110.0, 130.0], entry=100.0, stop=90.0)
    with_entry = L.excursions_r([100.0, 110.0, 130.0], [100.0, 110.0, 130.0], entry=100.0, stop=90.0)
    assert without["mae_r"] == pytest.approx(1.0)      # wrong: implies it never traded at entry
    assert with_entry["mae_r"] == pytest.approx(0.0)   # right


def test_weekly_marks_understate_the_true_excursion():
    """The declared direction of the fallback's error: bounded by the truth, never beyond it."""
    daily_hl_low, daily_hl_high = 80.0, 150.0        # intra-week extremes
    marks = [100.0, 95.0, 140.0, 120.0]              # weekly closes miss both
    coarse = L.excursions_r(marks, marks, entry=100.0, stop=90.0)
    fine = L.excursions_r([daily_hl_high], [daily_hl_low], entry=100.0, stop=90.0)
    assert coarse["mae_r"] > fine["mae_r"], "a weekly MAE must be no worse than the daily truth"
    assert coarse["mfe_r"] < fine["mfe_r"], "a weekly MFE must be no better than the daily truth"


def test_snapshot_marks_skip_reruns_and_carry_one_print_per_as_of(tmp_path, monkeypatch):
    import json as _json
    monkeypatch.setattr(C, "ROOT", tmp_path)
    for name, px in (("2026-07-24", 100.0), ("2026-07-24__rerun-20260804T215840Z", 100.0),
                     ("2026-07-31", 110.0)):
        d = tmp_path / "results" / "archive" / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "paper_portfolio_weekly.json").write_text(
            _json.dumps({"positions": {"AAA": {"current_price": px}}}), encoding="utf-8")
    marks = C._snapshot_marks()
    assert list(marks["AAA"].to_numpy()) == [100.0, 110.0], "a rerun is not an additional print"


def test_a_closed_trade_the_book_held_without_excursions_is_a_DEFECT(built):
    """The whole point of A3: this may never be silently null again.

    A closed row with committed marks (`mark_prints > 0`) and no `mae_r` fails --validate. A closed row
    the capital book never funded has no committed basis and is a NOTE, not a defect (0146: the closed
    history is the uncapped tracker's).
    """
    df = built.copy()
    closed = df[df["exit_reason"].notna()]
    held = closed[closed["mark_prints"].fillna(0) > 0]
    assert len(held), "fixture has no funded closure — this test would be vacuous"
    assert held["mae_r"].notna().all(), "a held closure is missing its excursion"
    assert not C.holes(df), C.holes(df)

    broken = df.copy()
    broken.loc[held.index[0], "mae_r"] = np.nan
    problems = C.holes(broken)
    assert any("no excursion measurement" in p for p in problems), problems


def test_an_unfunded_closure_is_a_note_not_a_hole(built):
    df = built.copy()
    closed = df[df["exit_reason"].notna()]
    unheld = closed[closed["mark_prints"].fillna(0) == 0]
    if not len(unheld):
        pytest.skip("every closed trade was funded in this snapshot")
    assert unheld["mae_r"].isna().all()
    assert any("no committed price basis" in n for n in C.notes(df))
    assert not any("excursion" in p for p in C.holes(df))


def test_the_index_column_is_a_declared_hole_not_a_silent_null():
    assert "nifty_same_window_pct" in C.DECLARED_HOLES
    assert "2026-07-03" in C.DECLARED_HOLES["nifty_same_window_pct"]


# ---------------------------------------------------- management events joined (2026-09-29)
def test_events_join_on_fill_date_and_absent_stream_is_none_not_zero(tmp_path, monkeypatch):
    import json as _j
    monkeypatch.setattr(C, "EVENTS", tmp_path / "missing.jsonl")
    assert C._events() is None, "no stream must read as None, never as 'zero events'"

    ev = tmp_path / "management_events.jsonl"
    ev.write_text("\n".join(_j.dumps(r) for r in [
        {"ticker": "CUB", "entry_date": "2026-07-06", "event_type": "partial_book", "fraction": 0.4},
        {"ticker": "CUB", "entry_date": "2026-07-06", "event_type": "partial_book", "fraction": 0.4},
        {"ticker": "CUB", "entry_date": "2026-07-06", "event_type": "trail_update"},
    ]) + "\n", encoding="utf-8")
    monkeypatch.setattr(C, "EVENTS", ev)
    got = C._events()
    assert len(got[("CUB", "2026-07-06")]) == 3
    assert ("CUB", "2026-07-03") not in got, "keyed on the FILL date, not the signal date"


def test_an_erased_trade_is_declared_by_name_and_only_it_is_excused():
    """Owner option (c), 2026-10-13: HEG's erased trade is a named hole, not a silent pass. The excuse
    is per trade_id — any OTHER entered trade with no outcome must still fail --validate."""
    import pandas as pd
    df = pd.DataFrame([
        {"trade_id": "HEG:2026-07-24", "state": "open", "status": None, "exit_reason": None,
         "entry": 1.0, "stop": 0.9, "stop_width_pct": 10.0},
        {"trade_id": "ZZZ:2026-07-24", "state": "open", "status": None, "exit_reason": None,
         "entry": 1.0, "stop": 0.9, "stop_width_pct": 10.0},
    ])
    assert any("1 entered trade(s) with no outcome" in h for h in C.holes(df)), "ZZZ must still fail"
    assert not any("no outcome" in h for h in C.holes(df.iloc[:1])), "HEG alone is declared"

def test_the_live_ledger_names_the_erased_trade(built):
    assert any("HEG:2026-07-24" in n and "ERASED" in n for n in C.notes(built))


# --------------------------------------------------------------------------- forward stop record (2026-11-19)
def _row(**kw):
    base = {"trade_id": "X:2026-12-04", "ticker": "X", "signal_date": "2026-12-04", "as_of_snapshot": "2026-12-04",
            "state": "open", "entry": 100.0, "stop": 92.0, "stop_width_pct": 8.0, "status": "ACTIVE",
            "exit_reason": None, "r_multiple": None, "engine_stop": 92.0, "engine_stop_source": "recorded"}
    base.update(kw)
    return pd.DataFrame([base])


def test_a_new_forward_row_without_the_engine_stop_fails_validation():
    """Owner 2026-11-19: every forward row must carry the engine's own stop, written at the time of the event."""
    holes = C.holes(_row(engine_stop=None, engine_stop_source=None))
    assert any("without a RECORDED engine stop" in h for h in holes)


def test_an_inferred_engine_stop_on_a_new_forward_row_also_fails():
    holes = C.holes(_row(engine_stop=91.5, engine_stop_source="inferred"))
    assert any("without a RECORDED engine stop" in h for h in holes)


def test_a_recorded_engine_stop_passes_and_old_rows_may_stay_inferred():
    assert not any("RECORDED engine stop" in h for h in C.holes(_row()))
    old = _row(as_of_snapshot="2026-10-01", signal_date="2026-10-01", trade_id="X:2026-10-01",
               engine_stop=91.5, engine_stop_source="inferred")
    assert not any("RECORDED engine stop" in h for h in C.holes(old))


def test_backfill_prefers_the_archive_and_never_overwrites_it_with_an_inference():
    arch = {("X", "2026-10-01"): {"engine_stop": 90.0, "engine_stop_source": "archive_active_row"}}
    got = C._engine_stop_fields(arch, {}, "X", "2026-10-01", entry=100.0, width_engine=5.0)
    assert got["engine_stop"] == 90.0 and got["engine_stop_source"] == "archive_active_row"
    inf = C._engine_stop_fields({}, {}, "X", "2026-10-01", entry=100.0, width_engine=5.0)
    assert inf["engine_stop"] == 95.0 and inf["engine_stop_source"] == "inferred"
    none = C._engine_stop_fields({}, {}, "X", "2026-10-01", entry=100.0, width_engine=None)
    assert none["engine_stop"] is None and none["engine_stop_source"] is None


def test_the_cron_writes_trigger_and_fill_for_a_weekly_close_stop():
    import run_bhanushali_cron as CR
    dates = pd.to_datetime(["2026-11-12", "2026-11-13", "2026-11-16"])
    rec = CR._stop_record(engine_stop=92.004, reason="stop", exit_date="2026-11-16", exit_px=90.5, dates=dates)
    assert rec == {"engine_stop": 92.0, "engine_stop_source": "recorded", "exit_trigger_date": "2026-11-13",
                   "exit_trigger_basis": "weekly_close", "exit_fill_date": "2026-11-16", "exit_fill_price": 90.5}
    opn = CR._stop_record(engine_stop=92.0)
    assert opn["engine_stop"] == 92.0 and opn["exit_fill_date"] is None and opn["exit_trigger_basis"] is None
    tgt = CR._stop_record(engine_stop=92.0, reason="targets", exit_date="2026-11-16", exit_px=116.0, dates=dates)
    assert tgt["exit_trigger_basis"] == "intraday_limit" and tgt["exit_trigger_date"] == "2026-11-16"


# ------------------------------------------------- owner 2026-11-28: a missing stop is RED, never an abort
def test_a_forward_row_missing_the_engine_stop_shows_red_in_the_health_report(tmp_path):
    import scan_health as H
    led = tmp_path / "attribution_ledger.csv"
    pd.concat([_row(engine_stop=None, engine_stop_source=None),
               _row(trade_id="Y:2026-12-04", ticker="Y")]).to_csv(led, index=False)
    r = H.check_stop_record(led)
    assert r.status == H.RED and [f.key for f in r.findings] == ["stop-record:X:2026-12-04"]
    green = H.CheckResult("other", "other", H.GREEN, True, 0, [])
    res = H.run_all([("other", lambda: green), ("stop-record", lambda: H.check_stop_record(led))])
    assert [x.name for x in res] == ["other", "stop-record"]   # every check ran; nothing skipped
    assert H.overall(res) == H.RED


def test_a_recorded_stop_is_green_and_a_missing_ledger_is_amber_not_a_crash(tmp_path):
    import scan_health as H
    led = tmp_path / "attribution_ledger.csv"
    _row().to_csv(led, index=False)
    assert H.check_stop_record(led).status == H.GREEN
    assert H.check_stop_record(tmp_path / "absent.csv").status == H.AMBER


def test_a_failing_stop_record_never_aborts_the_scan(tmp_path):
    """The record is written after signals/history and before analytics/portfolio: it must not raise."""
    import run_bhanushali_cron as CR

    def boom():
        raise KeyError("stop0")
    out = tmp_path / CR.STOP_RECORD_FILE
    assert CR.write_stop_record(out, boom) is False          # no exception escapes
    assert out.read_text(encoding="utf-8").strip() == "[]"   # an empty record -> scan health shows the rows RED
    assert CR.write_stop_record(out, lambda: [{"ticker": "X"}]) is True
    src = Path(CR.__file__).read_text(encoding="utf-8")
    main_src = src[src.index("def main("):]
    assert "write_stop_record(sd / STOP_RECORD_FILE" in main_src
    assert main_src.index("signals_history_weekly.json\").write_text") < main_src.index("write_stop_record(")
    assert main_src.index("write_stop_record(") < main_src.index("paper_portfolio_weekly.json\").write_text")


def test_a_stop_recorded_under_the_entry_date_is_found_for_a_row_keyed_by_the_card_date():
    """ABB / APARINDS 2026-12-04: cards of Friday 12-04 filled Monday 12-07. The scan recorded both stops under the
    entry date; the exact card-date lookup missed them and turned the scan and CI red."""
    rec = {("X", "2026-12-07"): {"engine_stop": 95.0, "engine_stop_source": "recorded"}}
    for arch, now in ((rec, {}), ({}, rec)):
        got = C._engine_stop_fields(arch, now, "X", "2026-12-04", entry=100.0, width_engine=5.0, bought="2026-12-07")
        assert (got["engine_stop"], got["engine_stop_source"]) == (95.0, "recorded")
    # an older trade in the same name is never borrowed, and an unfilled card gets nothing
    old = {("X", "2026-11-02"): {"engine_stop": 80.0, "engine_stop_source": "recorded"}}
    assert C._engine_stop_fields(old, {}, "X", "2026-12-04", entry=100.0, width_engine=None, bought="2026-12-07")["engine_stop"] is None
    assert C._engine_stop_fields(rec, {}, "X", "2026-12-04", entry=100.0, width_engine=None)["engine_stop"] is None


def test_the_built_ledger_carries_the_recorded_stop_of_a_card_filled_the_next_monday(built):
    """End to end on the committed record: the old card-date lookup left both of these without a stop."""
    df = built.set_index("trade_id")
    for tid, stop in (("ABB:2026-12-04", 7052.0), ("APARINDS:2026-12-04", 14000.4)):
        assert df.loc[tid, "bought_date"] == "2026-12-07"
        assert (df.loc[tid, "engine_stop"], df.loc[tid, "engine_stop_source"]) == (stop, "recorded")
    assert C.missing_engine_stops(built) == []
