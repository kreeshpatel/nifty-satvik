"""Owner 2026-12-03: the card prints the engine's fill band. The cron's printed zone must equal the band the engine
fills on (signal-week low..high), and every closed and open issued call must have filled inside its record band."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import run_bhanushali_cron as C  # noqa: E402

ROWS = [r for r in json.loads((ROOT / "results" / "issued_calls.json").read_text(encoding="utf-8"))["rows"]
        if r["state"] in ("EXITED", "FILLED")]


def test_the_cron_prints_the_engine_band():
    g = C._buy_guidance(entry=166.39, lo=145.25, hi=168.0, wo=150.0, wc=166.0)
    assert (g["buy_zone_low"], g["buy_zone_high"]) == (145.25, 168.0)


def test_every_closed_and_open_call_filled_inside_its_record_band():
    assert sum(r["state"] == "EXITED" for r in ROWS) >= 22
    bad = [r["id"] for r in ROWS if not (r["band_low"] <= r["fill_price"] <= r["band_high"])]
    assert not bad, f"fills outside the record's band: {bad}"
