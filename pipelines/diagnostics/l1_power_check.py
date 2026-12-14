"""0153-A1 power check (owner 2026-12-08, B3). Synthetic only: the smallest true MASE improvement the A1 rule (beat
BOTH baselines: R <= 0.95 and company-block bootstrap upper < 1.00) detects with 80% power, on panels shaped like the
real data (2,215 companies, 7.74% missing quarters, both measured in readiness.json). No real value is read.

    python pipelines/diagnostics/l1_power_check.py [--n-sims 10] [--n-boot 1000]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from nq.research import l1_harness as h  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "2026-12_0153_l1_harness" / "power_check.json"
STRENGTHS = (0.10, 0.12, 0.14, 0.16, 0.18, 0.20)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-sims", type=int, default=10)
    ap.add_argument("--n-boot", type=int, default=1000)
    a = ap.parse_args(argv)
    t0 = time.time()
    res = h.power_check(STRENGTHS, n_sims=a.n_sims, n_boot=a.n_boot, seed=20261208)
    res["runtime_s"] = round(time.time() - t0, 1)
    res["method"] = h.power_check.__doc__
    OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "method"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
