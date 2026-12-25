"""MEASUREMENT: RP-37 / SL-10 stop floor, the trade review (owner 2026-12-25).

Method: diagnostics/research/2026-12_rp37_stop_floor/METHOD.md (committed before compute, 6e416f8f).

    python pipelines/diagnostics/diag_rp37_stop_floor_2026_12.py [--live-only]

No trial counter moves; no lab run ledger is written; the backtest part asserts its last bar <= 2024-06-30.
"""
from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "diagnostics" / "research" / "2026-12_rp37_stop_floor"
PIN = "f6d57fc1"                       # results/issued_calls.json as_of 2026-12-24
SEED = 20261225
N_PERM = 20_000
N_BOOT = 10_000
FAST_SESSIONS = 11


def load_live(pin: str = PIN) -> list[dict]:
    doc = json.loads(subprocess.run(["git", "show", f"{pin}:results/issued_calls.json"], cwd=ROOT,
                                    capture_output=True, text=True, check=True).stdout)
    assert doc["as_of"] == "2026-12-24", doc["as_of"]
    return [r for r in doc["rows"] if r.get("state") in ("FILLED", "EXITED") and r.get("stop0") is not None]


def owner_r(r: dict) -> float:
    return float(r["r_hybrid"] if r["state"] == "EXITED" else r["r_now"])


def rupees(r: dict) -> float:
    v = r.get("net_total_inr")
    return float(v if v is not None else r.get("pnl_inr") or 0.0)


def tight(r: dict) -> bool | None:
    """Stop inside noise: (fill - stop0)/fill < atr13/fill. None when the ATR is unavailable."""
    a = r.get("atr13_signal")
    if a is None:
        return None
    f = float(r["fill_price"])
    return (f - float(r["stop0"])) / f < float(a) / f


def diff_means(x: np.ndarray, lab: np.ndarray) -> float:
    """mean R (stop >= 1 ATR, lab False) minus mean R (stop < 1 ATR, lab True)."""
    return float(x[~lab].mean() - x[lab].mean())


def permutation_p(x, lab, n=N_PERM, seed=SEED, blocks=None) -> float:
    """One-sided p: share of shuffles with a difference >= observed. With `blocks`, labels shuffle within blocks."""
    rng = np.random.default_rng(seed)
    x, lab = np.asarray(x, float), np.asarray(lab, bool)
    obs = diff_means(x, lab)
    hits = 0
    if blocks is None:
        for _ in range(n):
            hits += diff_means(x, rng.permutation(lab)) >= obs - 1e-12
    else:
        blocks = np.asarray(blocks)
        idx = [np.flatnonzero(blocks == b) for b in np.unique(blocks)]
        for _ in range(n):
            p = lab.copy()
            for ii in idx:
                p[ii] = rng.permutation(lab[ii])
            if p.all() or (~p).all():
                continue
            hits += diff_means(x, p) >= obs - 1e-12
    return hits / n


def cluster_bootstrap(x, lab, clusters, n=N_BOOT, seed=SEED) -> dict:
    rng = np.random.default_rng(seed + 1)
    x, lab, clusters = np.asarray(x, float), np.asarray(lab, bool), np.asarray(clusters)
    ids = np.unique(clusters)
    members = {c: np.flatnonzero(clusters == c) for c in ids}
    out = []
    for _ in range(n):
        pick = np.concatenate([members[c] for c in rng.choice(ids, size=len(ids), replace=True)])
        lb = lab[pick]
        if lb.all() or (~lb).all():
            continue
        out.append(diff_means(x[pick], lb))
    out = np.asarray(out)
    return {"p5": float(np.percentile(out, 5)), "p50": float(np.percentile(out, 50)),
            "p95": float(np.percentile(out, 95)), "share_le_0": float((out <= 0).mean()), "n": int(len(out))}


def side(rows: list[dict], rfn) -> dict:
    return {"n": len(rows), "sum_R": round(sum(rfn(r) for r in rows), 3),
            "mean_R": round(float(np.mean([rfn(r) for r in rows])), 4) if rows else None,
            "rupees": round(sum(rupees(r) for r in rows), 0)}


def live(rows: list[dict]) -> dict:
    res: dict = {"n_rows": len(rows), "pin": PIN}
    closed = [r for r in rows if r["state"] == "EXITED"]
    opened = [r for r in rows if r["state"] == "FILLED"]
    res["closed"] = side(closed, owner_r)
    res["open"] = side(opened, owner_r)
    res["open_all_r_hybrid"] = side(opened, lambda r: float(r["r_hybrid"]))
    lab_rows = [r for r in rows if tight(r) is not None]
    res["atr_unavailable"] = [r["id"] for r in rows if tight(r) is None]
    t = [r for r in lab_rows if tight(r)]
    w = [r for r in lab_rows if not tight(r)]
    for name, rfn in (("owner_R", owner_r), ("all_r_hybrid", lambda r: float(r["r_hybrid"]))):
        x = np.array([rfn(r) for r in lab_rows])
        lab = np.array([bool(tight(r)) for r in lab_rows])
        res[name] = {"tight_lt_1atr": side(t, rfn), "wide_ge_1atr": side(w, rfn),
                     "diff_wide_minus_tight": round(diff_means(x, lab), 4),
                     "perm_p_one_sided": permutation_p(x, lab),
                     "perm_p_week_blocks": permutation_p(x, lab, blocks=[r["issued_date"] for r in lab_rows]),
                     "cluster_bootstrap_by_ticker": cluster_bootstrap(x, lab, [r["ticker"] for r in lab_rows])}
    fast = [r for r in closed if r.get("sessions") is not None and int(r["sessions"]) <= FAST_SESSIONS]
    b = [float(r["bench_return_pct"]) for r in fast if r.get("bench_return_pct") is not None]
    res["fast_stopouts"] = {**side(fast, owner_r), "n_tight": sum(1 for r in fast if tight(r)),
                            "mean_bench_return_pct": round(float(np.mean(b)), 3) if b else None,
                            "exit_reasons": dict(Counter(r.get("exit_reason") for r in fast))}

    # item 4: sector crowding per issue week
    weeks = defaultdict(list)
    for r in rows:
        weeks[r["issued_date"]].append(r)
    per_week = []
    crowded_ids = set()
    for d, rs in sorted(weeks.items()):
        c = Counter(r.get("sector") for r in rs)
        top_sector, top_n = c.most_common(1)[0]
        per_week.append({"week": d, "n_calls": len(rs), "by_sector": dict(c), "top_sector": top_sector,
                         "top_share": round(top_n / len(rs), 3)})
        crowded_ids |= {r["id"] for r in rs if c[r.get("sector")] >= 3}
    cr = [r for r in rows if r["id"] in crowded_ids]
    rest = [r for r in rows if r["id"] not in crowded_ids]
    res["sector_crowding"] = {"per_week": per_week, "sector_totals": dict(Counter(r.get("sector") for r in rows)),
                              "crowded": side(cr, owner_r), "rest": side(rest, owner_r),
                              "crowded_all_r_hybrid": side(cr, lambda r: float(r["r_hybrid"])),
                              "rest_all_r_hybrid": side(rest, lambda r: float(r["r_hybrid"]))}

    # ADDED AFTER FIRST LOOK (METHOD "Added after first look"): no issue week had >= 3 names in one sector, so the
    # owner's split is empty. Three variants, counted toward multiplicity: a threshold of >= 2, and Banking plus
    # Finance_NBFC treated as one financials group (15 of 49 live).
    def grp(r, merge):
        return "Financials" if merge and r.get("sector") in ("Banking", "Finance_NBFC") else r.get("sector")
    variants = {}
    for name, k, merge in (("ge2_sector", 2, False), ("ge3_financials_merged", 3, True), ("ge2_financials_merged", 2, True)):
        ids = set()
        for d, rs in weeks.items():
            c = Counter(grp(r, merge) for r in rs)
            ids |= {r["id"] for r in rs if c[grp(r, merge)] >= k}
        a = [r for r in rows if r["id"] in ids]
        b = [r for r in rows if r["id"] not in ids]
        variants[name] = {"crowded": side(a, lambda r: float(r["r_hybrid"])),
                          "rest": side(b, lambda r: float(r["r_hybrid"]))}
    res["sector_crowding"]["added_after_first_look"] = variants

    # item 5: gap-through among closed losses
    losses = [r for r in closed if owner_r(r) < 0]
    gt = {}
    for cut in (-1.3, -1.0):
        hit = [r for r in losses if r.get("r_net") is not None and float(r["r_net"]) < cut]
        gt[str(cut)] = {"n": len(hit), "of_losses": len(losses), "share": round(len(hit) / len(losses), 3) if losses else None,
                        "mean_designed_r_net": round(float(np.mean([float(r["r_net"]) for r in hit])), 3) if hit else None,
                        "mean_hybrid_R": round(float(np.mean([owner_r(r) for r in hit])), 3) if hit else None}
    stops = [r for r in losses if r.get("exit_reason") == "stop"]
    for nm, S in (("losses", losses), ("stop_exits", stops)):
        h = [float(r["r_hybrid"]) for r in S]
        gt[f"hybrid_{nm}"] = {"n": len(S), "lt_-1.3": sum(v < -1.3 for v in h), "lt_-1.0": sum(v < -1.0 for v in h),
                              "mean_hybrid_R": round(float(np.mean(h)), 3) if h else None,
                              "n_tight_among_designed_lt_-1.3": sum(1 for r in S if float(r["r_net"]) < -1.3 and tight(r))}
    res["gap_through"] = {**gt, "mean_realised_loss_designed_r_net": round(float(np.mean(
        [float(r["r_net"]) for r in losses if r.get("r_net") is not None])), 3) if losses else None,
        "mean_realised_loss_hybrid_R": round(float(np.mean([owner_r(r) for r in losses])), 3) if losses else None}
    return res


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"method": "diagnostics/research/2026-12_rp37_stop_floor/METHOD.md", "live": live(load_live())}
    if "--live-only" not in argv:
        import rp37_backtest as BT        # noqa: PLC0415 - heavy; the live part runs without the engine
        res["backtest"] = BT.run_all()
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(res["live"], indent=1, default=str)[:6000])
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
