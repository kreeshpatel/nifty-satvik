"""`run_bhanushali_cron.py --state-dir` must keep every results/ read and write inside the state dir.

The 2026-12-02 Saturday pre-flight ran the scan with --state-dir in a throwaway worktree. results/ stayed unchanged, but
one read still reached the real results/ folder: the history guard's open-ticker list (`open_tickers(ROOT / "results")`),
so a state-dir run guarded the production book's open trades instead of its own. This test pins the fix and fails if a
new hard-coded results/ path appears.
"""
from __future__ import annotations

import re
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / "scripts" / "run_bhanushali_cron.py").read_text(encoding="utf-8")

# Every line that may name the default results folder, and why it is allowed.
ALLOWED = {
    "from config import NSE_HOLIDAYS, RESULTS_DIR": "the import",
    "SAC.capture_path(RESULTS_DIR)": "capture_signal_axes default, used only when no path is passed; main passes sd",
    'ap.add_argument("--state-dir", default=str(RESULTS_DIR))': "the CLI default: a normal run writes results/",
    "if results_dir is not None else RESULTS_DIR": "_refresh_ohlcv fallback for direct callers; main passes sd",
}


def test_no_hard_coded_results_paths_outside_the_allowed_defaults():
    hits = [ln.strip() for ln in SRC.splitlines()
            if re.search(r'RESULTS_DIR|ROOT\s*/\s*"results"', ln) and not ln.strip().startswith("#")]
    bad = [h for h in hits if not any(a in h for a in ALLOWED)]
    assert not bad, f"hard-coded results/ path(s) that ignore --state-dir: {bad}"


def test_main_threads_the_state_dir_into_the_history_guard():
    assert "results_dir=sd)" in SRC                       # _refresh_ohlcv(..., results_dir=sd)
    assert 'open_tickers(ROOT / "results")' not in SRC


def test_main_passes_sd_to_every_results_writer():
    for call in ("path=sd / \"signal_axes_capture.jsonl\"", "genuine_move_releases(ohlcv, args.start, sd)",
                 "write_call_tranches(sd,", "run_ca_engine_pass(sd,", "live_pretrade_refusal(sd,"):
        assert call in SRC, f"main no longer passes the state dir to: {call}"
