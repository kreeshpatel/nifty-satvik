"""Nifty Midcap 150 TRI: the weekly scan tops it up before the issued-calls record reads it, and scan_health
flags it AMBER when more than 5 NSE sessions stale (owner 2026-11-29)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import scan_health as SH  # noqa: E402


def _tri(tmp_path, last):
    p = tmp_path / "tri.csv"
    p.write_text(f"date,tri\n2026-11-02,100\n{last},101\n", encoding="utf-8")
    return p


def test_fresh_tri_is_green(tmp_path):
    r = SH.check_benchmark_tri(_tri(tmp_path, "2026-11-27"), today="2026-12-01")
    assert r.status == SH.GREEN and "2026-11-27" in r.note


def test_tri_more_than_five_sessions_stale_is_amber(tmp_path):
    # 2026-11-13 -> 2026-12-01: 11-16..11-20 (5), 11-23, 11-25..11-27 (11-24 is a holiday), 11-30, 12-01
    r = SH.check_benchmark_tri(_tri(tmp_path, "2026-11-13"), today="2026-12-01")
    assert r.status == SH.AMBER and any("benchmark data ends" in f.message for f in r.findings)


def test_missing_tri_is_amber_not_a_crash(tmp_path):
    r = SH.check_benchmark_tri(tmp_path / "absent.csv", today="2026-12-01")
    assert r.status == SH.AMBER


def test_check_is_registered():
    assert ("benchmark-tri", SH.check_benchmark_tri) in SH.CHECKS


def test_cron_tops_up_the_tri_before_the_issued_calls_record():
    src = (ROOT / "scripts" / "run_bhanushali_cron.py").read_text(encoding="utf-8")
    assert src.index("    update_midcap150_tri()") < src.index("    write_issued_calls(sd, envelope")
    wf = (ROOT / ".github" / "workflows" / "cron-bhanushali-scanner.yml").read_text(encoding="utf-8")
    assert "opt diagnostics/research/benchmarks/tri/nifty_midcap_150_tri.csv" in wf


def test_cron_top_up_never_raises(monkeypatch, tmp_path):
    import run_bhanushali_cron as C
    import importlib.util
    real = importlib.util.spec_from_file_location

    def boom(*a, **k):
        raise RuntimeError("offline")
    monkeypatch.setattr(importlib.util, "spec_from_file_location", boom)
    assert C.update_midcap150_tri(tmp_path / "x.csv") is False
    monkeypatch.setattr(importlib.util, "spec_from_file_location", real)
