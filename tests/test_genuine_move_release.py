"""GENUINE_MOVE automatic release of the corporate-action hold (owner decision 2026-11-29, live)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from nq.data import genuine_move as GM  # noqa: E402


def _vendor(closes, opens=None, start="2026-11-17"):
    idx = pd.bdate_range(start, periods=len(closes))
    return pd.DataFrame({"Open": opens or closes, "Close": closes}, index=idx)


def _bhav(sym, day, close):
    return pd.DataFrame({"symbol": [sym], "series": ["EQ"], "date": [pd.Timestamp(day)], "close": [close]})


def test_aplapollo_like_genuine_fall_is_released(tmp_path):
    v = {"APLAPOLLO": _vendor([2161.2, 2147.9, 2121.6, 1670.0, 1476.0])}
    day = v["APLAPOLLO"].index[3]
    got = GM.live_releases(v, "2026-11-01", "2026-11-27", tmp_path,
                           fetch_bhav=lambda d: pd.concat([_bhav("APLAPOLLO", v["APLAPOLLO"].index[3], 1670.0),
                                                           _bhav("APLAPOLLO", v["APLAPOLLO"].index[4], 1476.0)]),
                           listing_fn=lambda a, b: [{"symbol": "APLAPOLLO", "exDate": "08-Sep-2026", "subject": "Dividend - Rs 8.50 Per Share"}],
                           bc_fn=lambda days: [], changes_fn=lambda: pd.DataFrame(columns=["old", "new", "effective"]))
    assert (("APLAPOLLO", str(day.date())) in got)
    rows = [json.loads(x) for x in (tmp_path / "ca_events.jsonl").read_text().splitlines()]
    assert any(r["rule"] == "GENUINE_MOVE_RELEASE" and r["symbol"] == "APLAPOLLO" for r in rows)


def test_techm_like_vendor_break_is_not_released(tmp_path):
    v = {"TECHM": _vendor([881.0, 875.0, 861.5, 873.1], opens=[885.0, 873.55, 863.1, 859.9])}
    v["TECHM"].iloc[:2] *= 2          # vendor history broke on day 3: the old 1,750-level closes, then ~half
    got = GM.live_releases(v, "2026-11-01", "2026-11-27", tmp_path,
                           fetch_bhav=lambda d: _bhav("TECHM", d, 1723.0),
                           listing_fn=lambda a, b: [{"symbol": "TECHM", "exDate": "30-Nov-2026", "subject": "Bonus 1:1"}],
                           bc_fn=lambda days: [], changes_fn=lambda: pd.DataFrame(columns=["old", "new", "effective"]))
    assert got == set()                 # vendor 861.5 vs exchange 1723: closes disagree


def test_share_count_event_within_10_sessions_blocks_the_release():
    v = _vendor([100, 101, 80, 81, 82])
    cands = GM.hold_candidates({"X": v}, "2026-11-01")
    recs = GM.decide_releases(cands, _bhav("X", cands[0][1], 80.2), [{"symbol": "X", "exDate": v.index[4].strftime("%d-%b-%Y"),
                                                                    "subject": "Rights 1:7 @ Premium Rs 95"}],
                              {"X": v.index})
    assert recs[0]["released"] is False and "share-count" in recs[0]["reason"]


def test_fail_safe_paths_release_nothing():
    v = _vendor([100, 101, 80, 81])
    cands = GM.hold_candidates({"X": v}, "2026-11-01")
    assert GM.decide_releases(cands, _bhav("X", cands[0][1], 80.0), None, {"X": v.index})[0]["released"] is False
    assert GM.decide_releases(cands, _bhav("X", "2020-01-01", 80.0), [], {"X": v.index})[0]["released"] is False
    open_only = _vendor([100, 101, 99], opens=[100, 101, 84])           # opened -17%, closed -2%
    c2 = GM.hold_candidates({"Y": open_only}, "2026-11-01")
    assert c2 and GM.decide_releases(c2, _bhav("Y", c2[0][1], 99.0), [], {"Y": open_only.index})[0]["released"] is False
    assert GM.live_releases({"X": v}, "2026-11-01", "2026-11-27", Path("."), fetch_bhav=lambda d: 1 / 0) == set()


def test_mode_switch_and_cron_wiring(tmp_path, monkeypatch):
    assert GM.release_mode() == "live"
    off = tmp_path / "c.json"
    off.write_text(json.dumps({"genuine_move_release": "shadow"}))
    assert GM.release_mode(off) == "shadow"
    import run_bhanushali_cron as CR
    monkeypatch.setattr(GM, "release_mode", lambda path=None: "shadow")
    assert CR.genuine_move_releases({}, "2026-07-04", tmp_path) == frozenset()
    src = (ROOT / "scripts" / "run_bhanushali_cron.py").read_text(encoding="utf-8")
    assert "ca_reviewed=load_ca_reviews() | genuine_move_releases(ohlcv, args.start, sd)" in src


def test_events_file_is_whitelisted_and_committed():
    sys.path.insert(0, str(ROOT / "tests"))
    import test_workflow_output_paths as W
    assert "results/ca_events.jsonl" in W.declared_add_paths()["cron-bhanushali-scanner.yml"]
    assert not W._is_ignored("results/ca_events.jsonl")


def test_model_config_documents_the_override():
    cfg = json.loads((ROOT / "models" / "bhanushali_weekly" / "config.json").read_text(encoding="utf-8"))
    assert cfg["live_ca_genuine_move_release"].startswith("2026-11-29 (owner decision")



def test_a_renamed_ticker_demerger_blocks_the_release():
    """HEG 2026-09-07: the listing API names the demerger HEGAM (the ticker since 2026-09-22). Before the fix
    the listing-only check found nothing for HEG and would have released a real corporate action."""
    v = _vendor([709.0, 728.25, 272.2, 258.6], start="2026-09-03")
    cands = GM.hold_candidates({"HEG": v}, "2026-09-01")
    changes = pd.DataFrame({"old": ["HEG"], "new": ["HEGAM"], "effective": ["22-SEP-2026"]})
    listing = [{"symbol": "HEGAM", "exDate": "07-Sep-2026", "subject": "Demerger"}]
    recs = GM.decide_releases(cands, _bhav("HEG", cands[0][1], 272.2), listing, {"HEG": v.index}, changes)
    assert recs[0]["released"] is False and "demerger" in recs[0]["reason"]
    bc_only = [{"symbol": "HEG", "exDate": "2026-09-07", "subject": "DEMERGER"}]          # the exchange record
    assert GM.decide_releases(cands, _bhav("HEG", cands[0][1], 272.2), bc_only, {"HEG": v.index}, None)[0]["released"] is False


def test_missing_rename_map_or_exchange_record_releases_nothing(tmp_path):
    v = {"X": _vendor([100, 101, 80, 81])}
    kw = dict(fetch_bhav=lambda d: _bhav("X", d, 80.0), listing_fn=lambda a, b: [])
    assert GM.live_releases(v, "2026-11-01", "2026-11-27", tmp_path, bc_fn=lambda d: None,
                            changes_fn=lambda: pd.DataFrame(columns=["old", "new", "effective"]), **kw) == set()
    assert GM.live_releases(v, "2026-11-01", "2026-11-27", tmp_path, bc_fn=lambda d: [], changes_fn=lambda: None, **kw) == set()
