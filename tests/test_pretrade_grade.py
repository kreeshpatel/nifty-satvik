"""SHADOW pre-trade grade (IDEA-27, Build track item 5).

* the cut-offs are exactly the ones METHOD.md pre-stated (diagnostics/research/2026-12_pretrade_grade/METHOD.md);
* no-peek: every factor at the signal date is unchanged when later data is appended or altered;
* owner-only: the shadow_grade* / shadow_p_win* keys are stripped for members;
* wiring: only the grade keys are written to the issued-call record, every other field byte-identical; a graded row
  stays frozen; no price data carries the prior; the committed record carries a backfilled grade on every call.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from nq.risk import pretrade_grade as PG  # noqa: E402
import pretrade_grade as PGL  # noqa: E402

D = pd.Timestamp("2024-03-15")                        # a Friday


def _bars(start="2021-01-04", end="2024-06-28", seed=3, price=100.0, vol=2e5):
    idx = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    c = price * np.exp(np.cumsum(rng.normal(0.0005, 0.015, len(idx))))
    o = c * np.exp(rng.normal(0, 0.008, len(idx)))
    return pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.01, "Low": np.minimum(o, c) * 0.99, "Close": c,
                         "Volume": vol}, index=idx)


# ── cut-offs, exactly as pre-stated ───────────────────────────────────────────────────────────────────
def test_cutoffs_exactly_as_method():
    assert [PG.score_ext(p) for p in (0.0, 1 / 3, 0.34, 2 / 3, 0.67, 1.0)] == [2, 2, 1, 1, 0, 0]
    assert [PG.score_gap(n) for n in (0, 1, 2, 4, 5, 20)] == [2, 2, 1, 1, 0, 0]
    assert [PG.score_liquidity(r) for r in (0.0, 0.000999, 0.001, 0.004999, 0.005, 0.1)] == [2, 2, 1, 1, 0, 0]
    assert [PG.score_event(*x) for x in ((False, False), (False, True), (True, False), (True, True))] == [2, 1, 0, 0]
    assert PG.score_crash(0, False) == 2 and PG.score_crash(1, False) == 1 and PG.score_crash(2, False) == 0
    assert PG.score_crash(0, True) == 0 and PG.score_crash(0, None) == 1 and PG.score_crash(None, False) == 1
    assert PG.score_crash(3, None) == 0
    assert [PG.score_cluster(n) for n in (0, 1, 2, 5)] == [2, 1, 0, 0]
    assert PG.score_index(True) == 0 and PG.score_index(False) == 2
    assert [PG.grade_of(s) for s in (14, 11, 10, 9, 8, 7, 6, 0)] == ["A", "A", "B", "B", "C", "C", "D", "D"]
    assert PG.FACTORS == ("ext", "gap_through", "liquidity", "event", "crash", "cluster", "index_overlap")
    assert (PG.SESSIONS_252, PG.MIN_SESSIONS, PG.EXT_REF_WEEKS, PG.EXT_MIN_REF) == (252, 126, 52, 26)
    assert (PG.LOCK_MIN_DROP, PG.BUY_WINDOW_DAYS, PG.EVENT_LOOKBACK_DAYS, PG.EQUITY) == (0.019, 7, 90, 1_000_000.0)


def test_unknown_inputs_score_one_and_are_listed():
    r = PG.grade_signal("X", D, None)
    assert r["scores"] == {"ext": 1, "gap_through": 1, "liquidity": 1, "event": 1, "crash": 1, "cluster": 1,
                           "index_overlap": 1}
    assert r["score"] == 7 and r["grade"] == "C" and r["missing"] == list(PG.FACTORS)


def test_event_window_and_point_in_time():
    rows = [{"file_date": "2024-03-14", "bm_date": "2024-03-20", "purpose": "Financial Results"}]
    assert PG.f_event(rows, D, True)["score"] == 0
    assert PG.f_event([dict(rows[0], purpose="Fund raising")], D, True)["score"] == 1
    assert PG.f_event([dict(rows[0], bm_date="2024-03-23")], D, True)["score"] == 2      # after the window
    assert PG.f_event([dict(rows[0], bm_date="2024-03-15")], D, True)["score"] == 2      # the signal day itself
    assert PG.f_event([dict(rows[0], file_date="2024-03-18")], D, True)["score"] == 2    # announced after d: unseen
    assert PG.f_event(rows, D, False)["score"] == 1 and not PG.f_event(rows, D, False)["known"]


def test_lower_lock_definition():
    df = _bars()
    i = df.index.get_loc(pd.Timestamp("2024-02-01"))
    pc = df["Close"].iloc[i - 1]
    for k in ("Open", "High", "Low", "Close"):
        df.iloc[i, df.columns.get_loc(k)] = pc * 0.95                                     # locked 5% down
    j = i + 3
    for k in ("Open", "High", "Low", "Close"):
        df.iloc[j, df.columns.get_loc(k)] = df["Close"].iloc[j - 1]                       # stale repeat: no move
    assert PG.lower_locks(df, D) == 1


def test_clusters_are_point_in_time():
    cl = PGL.Clusters(pd.DataFrame({"month_end": ["2024-02-29", "2024-03-29"], "symbol": ["X", "X"], "cluster": [3, 9]}))
    assert cl.of("X", "2024-03-15") == 3 and cl.of("X", "2024-03-29") == 3 and cl.of("X", "2024-04-01") == 9
    assert cl.of("X", "2024-02-29") is None


def test_surveillance_record_is_current_only_and_asm_history_is_pit():
    rec = {"lists": {"2026-12-02": {"asm_lt": {"X": 2}, "gsm": {"Y": "GSM - 0"}}}}
    assert PGL.record_flag(rec, "X", "2026-12-04") is True and PGL.record_flag(rec, "Y", "2026-12-04") is True
    assert PGL.record_flag(rec, "Z", "2026-12-04") is False
    assert PGL.record_flag(rec, "X", "2026-11-27") is None                               # before the record
    asm = pd.DataFrame({"symbol": ["X", "X"], "date": pd.to_datetime(["2023-01-02", "2023-06-01"]),
                        "eff_date": pd.to_datetime(["2023-01-03", "2023-06-02"]), "stage": [22.0, 0.0]})
    assert PGL.asm_flag(asm, "X", "2023-03-01") is True and PGL.asm_flag(asm, "X", "2023-06-01") is False
    assert PGL.asm_flag(asm, "X", "2018-06-01") is None                                  # before coverage


# ── no peek ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("seed", [1, 7])
def test_no_peek_price_factors_ignore_data_after_the_signal_date(seed):
    df = _bars(seed=seed)
    cut = df[df.index <= D]
    later = df[df.index > D].copy()
    rng = np.random.default_rng(seed)
    later[["Open", "High", "Low", "Close"]] *= rng.uniform(0.3, 3.0, size=(len(later), 1))
    later["Volume"] *= 50
    extra = _bars("2024-07-01", "2024-12-31", seed=seed + 1)
    variants = [cut, df, pd.concat([cut, later]), pd.concat([df, extra])]
    base = PG.grade_signal("X", D, cut)
    for v in variants:
        r = PG.grade_signal("X", D, v)
        assert r["scores"] == base["scores"] and r["factors"] == base["factors"]
    assert not {"ext", "gap_through", "liquidity"} & set(base["missing"])           # the factors were really computed
    assert base["factors"]["crash"]["locks"] is not None


def test_no_peek_card_geometry_and_atr():
    df = _bars()
    cut = df[df.index <= D]
    assert PG.card_geometry(df, D) == PG.card_geometry(cut, D)
    assert PG.weekly_atr13(df, D) == PG.weekly_atr13(cut, D)
    assert PG.median_traded_value(df, D) == PG.median_traded_value(cut, D)


# ── owner-only ────────────────────────────────────────────────────────────────────────────────────────
def test_owner_only_stripping():
    row = {"id": "A:x", "ticker": "A", "state": "FILLED", "shadow_grade": "A", "shadow_p_win": 0.51,
           "shadow_grade_score": 12, "shadow_grade_factors": {}, "shadow_grade_missing": [], "shadow_grade_source": "live"}
    m = PG.strip_owner_only(row)
    assert m == {"id": "A:x", "ticker": "A", "state": "FILLED"}
    assert set(PG.FIELDS) == {k for k in row if k.startswith(PG.OWNER_ONLY_PREFIXES)}
    src = (ROOT / "dashboard" / "backend" / "routers" / "signals.py").read_text(encoding="utf-8")
    assert '"shadow_grade", "shadow_p_win"' in src                                     # the API strips both prefixes


# ── wiring ────────────────────────────────────────────────────────────────────────────────────────────
def _rows():
    return json.loads((FROZEN / "results" / "issued_calls.json").read_text(encoding="utf-8"))["rows"]


def _inputs(table=None):
    return {"bm": {}, "bm_days": set(), "record": {"lists": {}}, "asm": None, "clusters": PGL.Clusters(None),
            "constituents": [], "table": table or {"grades": {g: {"p": p} for g, p in zip("ABCD", (.6, .5, .4, .3))}}}


def test_apply_writes_only_the_grade_keys_and_freezes():
    rows = [{k: v for k, v in r.items() if k not in PG.FIELDS} for r in _rows()]
    before = copy.deepcopy(rows)
    ohlcv = {r["ticker"]: _bars("2024-06-03", "2026-12-04", seed=i) for i, r in enumerate(rows)}
    PGL.apply_shadow_grade(rows, ohlcv, None, source="live", inputs=_inputs())
    for x, y in zip(before, rows):
        assert {k: v for k, v in y.items() if k not in PG.FIELDS} == x                  # live fields byte-identical
        assert y["shadow_grade"] in "ABCD" and y["shadow_grade_source"] == "live"
        assert y["shadow_p_win"] == {"A": .6, "B": .5, "C": .4, "D": .3}[y["shadow_grade"]]
    graded = copy.deepcopy(rows)
    other = {t: _bars("2024-06-03", "2026-12-04", seed=99) for t in ohlcv}              # different prices later
    PGL.apply_shadow_grade(rows, other, graded, source="live", inputs=_inputs())
    assert [{k: r[k] for k in PG.FIELDS} for r in rows] == [{k: r[k] for k in PG.FIELDS} for r in graded]


def test_no_price_data_writes_no_new_grade_and_carries_the_prior():
    rows = [{k: v for k, v in r.items() if k not in PG.FIELDS} for r in _rows()]
    prior = copy.deepcopy(_rows())
    PGL.apply_shadow_grade(rows, None, prior, inputs=_inputs())
    assert [r["shadow_grade"] for r in rows] == [r.get("shadow_grade") for r in prior]
    fresh = [{k: v for k, v in r.items() if k not in PG.FIELDS} for r in _rows()]
    PGL.apply_shadow_grade(fresh, None, None, inputs=_inputs())
    assert all(r["shadow_grade"] is None for r in fresh)


def test_open_positions_are_those_open_at_the_signal_date():
    rows = [{"id": "a", "ticker": "A", "state": "EXITED", "entry_date": "2026-08-03", "exit_date": "2026-09-01"},
            {"id": "b", "ticker": "B", "state": "FILLED", "entry_date": "2026-08-10", "exit_date": None},
            {"id": "c", "ticker": "C", "state": "NOT_FILLED"},
            {"id": "d", "ticker": "D", "state": "FILLED", "entry_date": "2026-09-07", "exit_date": None}]
    assert [r["id"] for r in PGL.open_at(rows, "2026-08-28")] == ["a", "b"]
    assert [r["id"] for r in PGL.open_at(rows, "2026-09-01")] == ["b"]                  # exited that day
    assert [r["id"] for r in PGL.open_at(rows, "2026-09-04", exclude_id="b")] == []


def test_committed_record_carries_a_backfilled_grade_on_every_call():
    rows = _rows()
    assert len(rows) >= 51
    table = json.loads((PGL.TABLE_FILE).read_text(encoding="utf-8"))
    for r in rows:
        for k in PG.FIELDS:
            assert k in r, (r["id"], k)
        if r["shadow_grade_source"] == "backfilled":
            assert r["shadow_grade"] in "ABCD"
            assert r["shadow_p_win"] == round(table["grades"][r["shadow_grade"]]["p"], 4)
            assert r["shadow_grade_score"] == sum(f["score"] for f in r["shadow_grade_factors"].values())
    assert sum(r["shadow_grade_source"] == "backfilled" for r in rows) >= 51


def test_grade_table_is_the_frozen_fit():
    t = json.loads(PGL.TABLE_FILE.read_text(encoding="utf-8"))
    assert t["fit_window"] == "entry 2017-01-01..2023-12-31" and t["n"] == sum(g["n"] for g in t["grades"].values())
    for g in t["grades"].values():
        assert abs(g["p"] - (g["wins"] + 2 * t["base_rate"]) / (g["n"] + 2)) < 1e-12


def test_build_record_grades_only_after_every_live_field_is_set(monkeypatch):
    """build_record with and without the grade step: the record differs only in the grade keys."""
    import issued_calls as IC
    snaps = IC.load_snapshots(FROZEN / "results" / "archive")
    ledger = json.loads((FROZEN / "results" / "signals_history_weekly.json").read_text(encoding="utf-8"))
    prior = _rows()
    as_of = json.loads((FROZEN / "results" / "issued_calls.json").read_text(encoding="utf-8"))["as_of"]
    a = IC.build_record(snaps, ledger, as_of, copy.deepcopy(prior))
    monkeypatch.setattr(IC.PGL, "apply_shadow_grade", lambda rows, *x, **k: [r.setdefault(f, None) for r in rows
                                                                              for f in PG.FIELDS])
    b = IC.build_record(snaps, ledger, as_of, copy.deepcopy(prior))
    strip = (lambda rec: json.dumps({**rec, "rows": [PG.strip_owner_only(r) for r in rec["rows"]]}, sort_keys=True,
                                    default=str))
    assert strip(a) == strip(b)


def test_live_inputs_fetch_missing_pr_zips_from_the_archive_feed(tmp_path):
    # owner 2026-12-06: F4 reads the archives bm feed (#266) on the live scan; research/backfill read the cache only
    seen = []
    PGL.load_bm("2026-12-01", "2026-12-04", raw_dir=tmp_path, fetch=lambda days, raw: seen.extend(days))
    assert [d.strftime("%Y-%m-%d") for d in seen] == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]
    PGL.load_bm("2026-12-01", "2026-12-04", raw_dir=tmp_path,
                fetch=lambda days, raw: (_ for _ in ()).throw(OSError("blocked")))   # fail-open
    src = (ROOT / "scripts" / "pretrade_grade.py").read_text(encoding="utf-8")
    assert 'fetch=fetch_pr_zips if source == "live" else None' in src


def test_grade_hidden_from_everyone_on_the_api():
    src = (ROOT / "dashboard" / "backend" / "routers" / "signals.py").read_text(encoding="utf-8")
    i = src.index('if not k.startswith(("shadow_grade", "shadow_p_win"))')
    assert "if not user.is_admin" not in src[src.rfind("\n", 0, i - 200):i]
