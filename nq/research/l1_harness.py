"""Pre-registration 0153, layer L1 (earnings-trend forecast): evaluation harness. LOCKED until 0153 is signed.

0153 section b: L1 must beat the seasonal random walk (same quarter last year, with drift) by at least 5% in mean
absolute scaled error (MASE), out of sample. Primary window from 2018-01, also reported with 2017 (amendment
2026-11-30); financials excluded; interior gaps stay NaN (amendment, PR #221).

Everything 0153 leaves open is a field of :class:`L1Spec` with no default (the GAPS list in
``diagnostics/research/2026-12_0153_l1_harness/README.md``).

The lock: :func:`run_l1` refuses a real panel unless :func:`signature_status` of the pre-registration is ``signed``.
Only panels made by :func:`make_synthetic_panel` (marked with an in-memory token) run while it is unsigned.
:func:`readiness_counts` reads presence only, never a value, and is not locked.

Point in time: a forecast at origin t uses only rows with ``broadcast_ts <= t`` (latest version known by t).
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from nq.research.holdout import TRAIN_END, assert_pre_holdout

ROOT = Path(__file__).resolve().parents[2]
PREREG_0153 = ROOT / "diagnostics" / "research" / "preregistry" / "0153-company-engine.md"
PREREG_A1 = ROOT / "diagnostics" / "research" / "preregistry" / "0153-A1.md"

SEASON = 4                                   # quarterly data, "same quarter last year"
KILL_IMPROVEMENT = 0.05                      # 0153 b: at least 5% better in MASE
PRIMARY_START = pd.Timestamp("2018-01-01")   # amendment 2026-11-30
ALSO_2017_START = pd.Timestamp("2017-01-01")
CUTOFF = pd.Timestamp(TRAIN_END)             # build instruction 2026-12-06 (see GAP-12)

SIG_RE = re.compile(r"^Owner signature: sha256=([0-9a-f]{64})\s*$")


# --------------------------------------------------------------------------------------------------- the lock
class L1Locked(RuntimeError):
    pass


def _norm(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def body_hash(body: str) -> str:
    """SHA-256 of the text above the signature line (UTF-8, line endings normalised to \\n)."""
    return hashlib.sha256(_norm(body).encode("utf-8")).hexdigest()


def _split(text: str) -> tuple[str, str | None]:
    """(body above the last non-blank line, that line) of a normalised text."""
    lines = _norm(text).split("\n")
    idx = max((i for i, ln in enumerate(lines) if ln.strip()), default=None)
    if idx is None:
        return "", None
    return "\n".join(lines[:idx]) + "\n", lines[idx]


def signature_line(text: str) -> str:
    """The line the owner appends to sign ``text`` as it stands (prints, writes nothing)."""
    body = _norm(text)
    if not body.endswith("\n"):
        body += "\n"
    return f"Owner signature: sha256={body_hash(body)}"


def signature_status(path: Path | str = PREREG_0153) -> str:
    """'signed' | 'unsigned' (last non-blank line is not a signature line) | 'tampered' (hash mismatch)."""
    text = Path(path).read_text(encoding="utf-8")
    body, last = _split(text)
    m = SIG_RE.match(last or "")
    if not m:
        return "unsigned"
    return "signed" if body_hash(body) == m.group(1) else "tampered"


def require_signed(path: Path | str = PREREG_0153) -> None:
    st = signature_status(path)
    if st != "signed":
        raise L1Locked(
            f"pre-registration {Path(path).name} is {st}: the 0153 L1 harness computes no forecast, outcome or "
            "metric on real data until the owner signs it (last line 'Owner signature: sha256=<hash of the text "
            "above>'). Synthetic panels and readiness_counts still run.")


class _SyntheticToken:
    """In-memory marker of a synthetic panel. A file on disk cannot carry it."""

    def __deepcopy__(self, memo):
        return self

    def __copy__(self):
        return self

    def __reduce__(self):
        raise TypeError("the synthetic-panel token cannot be pickled")


_SYNTHETIC = _SyntheticToken()


def is_synthetic(panel: pd.DataFrame) -> bool:
    return panel.attrs.get("nq_l1_synthetic") is _SYNTHETIC


# ---------------------------------------------------------------------------------------------- the spec
BASELINES = ("srw_nodrift", "srw_drift", "srw_drift_growth")
# GAP-14: 'primary_only' (the panel's 80%-coverage primary basis) or 'fixed_first_filing' (owner 2026-12-08, B3:
# consolidated where the company files consolidated results, otherwise standalone, fixed per company at its first
# in-sample filing; a company whose basis later changes is reported and kept on the fixed basis).
BASES = ("primary_only", "fixed_first_filing")
ADDITIVE_DRIFTS = ("expanding_mean", "last4_mean")
GROWTH_DRIFT = "median4_yoy_growth_shrunk50"     # 0153-A1 GAP-4 (C3)
GROWTH_SHRINK = 0.5                              # 0153-A1 GAP-4: median growth shrunk 50% toward zero
GROWTH_RATES = 4                                 # 0153-A1 GAP-4: the last 4 YoY growth rates ...
GROWTH_LOOKBACK = 8                              # ... found among the last 8 quarters <= T


@dataclass(frozen=True)
class L1Spec:
    """Every choice 0153 leaves open (README GAPS). No defaults on purpose: a real run needs the owner's values."""
    target: str              # GAP-1  panel column forecast
    horizon: int             # GAP-2  quarters after the last quarter known at the origin
    candidate: str           # GAP-3  key of CANDIDATES
    drift: str               # GAP-4  'expanding_mean' | 'last4_mean' (additive) | GROWTH_DRIFT (multiplicative)
    mase_scale: str          # GAP-5  'insample_snaive_m4'
    aggregation: str         # GAP-6  'pooled_mean' | 'mean_of_company_mase' | 'median_of_company_mase'
    improvement_kind: str    # GAP-7  'relative' | 'absolute'
    origins: tuple           # GAP-8  forecast origin timestamps
    actual_version: str      # GAP-9  'first' | 'latest_by_cutoff'
    min_pairs: int           # GAP-10 known seasonal pairs needed before a company is forecast
    window_on: str           # GAP-11 'origin' | 'target_quarter_end'
    universe: str            # GAP-13 'pit_nifty500' | 'all_filers'
    basis: str               # GAP-14 'primary_only' | 'fixed_first_filing'
    baselines: tuple         # A1 C1  baselines the candidate must ALL beat (subset of BASELINES, order kept)
    min_quarters: int        # A1 C6  known, non-NaN target quarters at the origin (0 = no requirement)
    min_points_per_company: int  # A1 C4 evaluated points a company needs to enter a per-company aggregate
    inference: str           # A1 C5  'point_only' | 'company_block_bootstrap'
    n_boot: int              # A1 C5  bootstrap resamples (0 with 'point_only')
    boot_seed: int           # A1 C5  bootstrap seed

    def validate(self) -> None:
        checks = {
            "drift": ADDITIVE_DRIFTS + (GROWTH_DRIFT,), "mase_scale": ("insample_snaive_m4",),
            "aggregation": ("pooled_mean", "mean_of_company_mase", "median_of_company_mase"),
            "improvement_kind": ("relative", "absolute"),
            "actual_version": ("first", "latest_by_cutoff"), "window_on": ("origin", "target_quarter_end"),
            "universe": ("pit_nifty500", "all_filers"), "basis": BASES,
            "inference": ("point_only", "company_block_bootstrap"),
        }
        for f, ok in checks.items():
            if getattr(self, f) not in ok:
                raise ValueError(f"L1Spec.{f}={getattr(self, f)!r}; allowed {ok}")
        if self.candidate not in CANDIDATES:
            raise ValueError(f"L1Spec.candidate={self.candidate!r}; registered {sorted(CANDIDATES)}")
        if self.horizon < 1 or self.min_pairs < 1 or not self.origins:
            raise ValueError("L1Spec: horizon >= 1, min_pairs >= 1 and at least one origin are required")
        if not self.baselines or any(b not in BASELINES for b in self.baselines) \
                or len(set(self.baselines)) != len(self.baselines):
            raise ValueError(f"L1Spec.baselines={self.baselines!r}; a non-empty, duplicate-free subset of {BASELINES}")
        if "srw_drift" in self.baselines and self.drift not in ADDITIVE_DRIFTS:
            raise ValueError("baseline 'srw_drift' is additive and needs an additive L1Spec.drift")
        if self.candidate == "srw_damped_growth" and self.drift != GROWTH_DRIFT:
            raise ValueError(f"candidate 'srw_damped_growth' needs L1Spec.drift={GROWTH_DRIFT!r}")
        if self.min_quarters < 0 or self.min_points_per_company < 1:
            raise ValueError("L1Spec: min_quarters >= 0 and min_points_per_company >= 1")
        if (self.inference == "company_block_bootstrap") != (self.n_boot > 0):
            raise ValueError("L1Spec: n_boot > 0 exactly when inference is 'company_block_bootstrap'")
        if self.inference == "company_block_bootstrap" and self.improvement_kind != "relative":
            raise ValueError("L1Spec: the bootstrap interval is on the ratio R, so improvement_kind must be 'relative'")


# --------------------------------------------------------------------------------------- forecast formulas
def seasonal_diffs(y: np.ndarray, m: int = SEASON) -> np.ndarray:
    """d(t) = y(t) - y(t-m) on a contiguous quarterly array (NaN where either side is NaN; never filled)."""
    d = np.full(len(y), np.nan)
    if len(y) > m:
        d[m:] = y[m:] - y[:-m]
    return d


def insample_scale(y: np.ndarray, m: int = SEASON) -> float:
    """Hyndman-Koehler MASE scale: mean |y(t) - y(t-m)| over the known pairs (seasonal naive, no drift)."""
    d = seasonal_diffs(y, m)
    d = d[np.isfinite(d)]
    return float(np.mean(np.abs(d))) if len(d) else np.nan


def drift_of(y: np.ndarray, how: str, m: int = SEASON) -> float:
    d = seasonal_diffs(y, m)
    d = d[np.isfinite(d)]
    if how == "last4_mean":
        d = d[-4:]
    return float(np.mean(d)) if len(d) else np.nan


def growth_pairs(y: np.ndarray, m: int = SEASON) -> tuple[np.ndarray, np.ndarray]:
    """(values y(t), bases y(t-m)) for the quarters t among the last GROWTH_LOOKBACK (t <= T) where both are known,
    whatever their sign. Oldest first."""
    n = len(y)
    a, b = [], []
    for t in range(max(m, n - GROWTH_LOOKBACK), n):
        if np.isfinite(y[t]) and np.isfinite(y[t - m]):
            a.append(y[t]); b.append(y[t - m])
    return np.asarray(a, dtype=float), np.asarray(b, dtype=float)


def growth_drift(y: np.ndarray, m: int = SEASON) -> tuple[float, bool]:
    """(undamped median growth, nonpos_base). 0153-A1 GAP-4 with the owner's drift rule (2026-12-08, B3): the last
    GROWTH_RATES known same-quarter pairs among the last GROWTH_LOOKBACK quarters; fewer than GROWTH_RATES ->
    NaN (lost_drift_history); if ANY of those GROWTH_RATES bases y(t-m) is <= 0, the drift is 0 (the forecast falls
    back to the seasonal random walk) and the case is flagged for counting; otherwise the median of the rates.
    Applies to the candidate and to 0153 section b's drift baseline (B1) alike."""
    a, b = growth_pairs(y, m)
    if len(a) < GROWTH_RATES:
        return np.nan, False
    a, b = a[-GROWTH_RATES:], b[-GROWTH_RATES:]
    if (b <= 0).any():
        return 0.0, True
    return float(np.median(a / b - 1.0)), False


def growth_rates(y: np.ndarray, m: int = SEASON) -> np.ndarray:
    """YoY growth y(t)/y(t-m) - 1 for the known pairs with a positive base (reporting only). Oldest first."""
    a, b = growth_pairs(y, m)
    return a[b > 0] / b[b > 0] - 1.0


def median_growth(y: np.ndarray, m: int = SEASON) -> float:
    """The drift growth_drift gives (0 when a base is <= 0; NaN, lost_drift_history, when history is short)."""
    return growth_drift(y, m)[0]


def _srw_base(y: np.ndarray, h: int, m: int = SEASON) -> tuple[float, int]:
    k = (h - 1) // m + 1
    j = len(y) - 1 + h - m * k
    if j < 0 or not np.isfinite(y[j]):
        return np.nan, k
    return float(y[j]), k


def srw_drift_forecast(y: np.ndarray, h: int, drift: float, m: int = SEASON) -> float:
    """Seasonal random walk with drift: y(T+h) = y(T+h-m*k) + k*drift, k = floor((h-1)/m) + 1, T = last index."""
    base, k = _srw_base(y, h, m)
    if not np.isfinite(base) or not np.isfinite(drift):
        return np.nan
    return float(base + k * drift)


def srw_growth_forecast(y: np.ndarray, h: int, growth: float, m: int = SEASON) -> float:
    """Seasonal random walk with multiplicative drift: y(T+h) = y(T+h-m*k) * (1 + growth)^k."""
    base, k = _srw_base(y, h, m)
    if not np.isfinite(base) or not np.isfinite(growth):
        return np.nan
    return float(base * (1.0 + growth) ** k)


def baseline_forecast(name: str, y: np.ndarray, h: int, spec: "L1Spec", m: int = SEASON) -> float:
    """B0 'srw_nodrift' = y(T+h-4k); 'srw_drift' = additive drift (spec.drift); B1 'srw_drift_growth' = 0153 b's
    drift as 0153-A1 reads it: the undamped median of the last 4 YoY growth rates."""
    if name == "srw_nodrift":
        return srw_drift_forecast(y, h, 0.0, m)
    if name == "srw_drift":
        return srw_drift_forecast(y, h, drift_of(y, spec.drift, m), m)
    if name == "srw_drift_growth":
        return srw_growth_forecast(y, h, median_growth(y, m), m)
    raise ValueError(name)


def foster_sar1(y: np.ndarray, h: int, spec: L1Spec, m: int = SEASON) -> float:
    """PLACEHOLDER candidate, not chosen by 0153 (GAP-3): Foster (1977) seasonal-difference AR(1),
    d(t) = a + phi*d(t-1) + e, by OLS on consecutive known pairs; forecast d recursively and add to y(t-m)."""
    d = seasonal_diffs(y, m)
    x, z = d[:-1], d[1:]
    ok = np.isfinite(x) & np.isfinite(z)
    if ok.sum() < max(spec.min_pairs, 3) or not np.isfinite(d[-1]):
        return np.nan
    xx, zz = x[ok], z[ok]
    vx = np.var(xx)
    if vx <= 0:
        return np.nan
    phi = float(np.cov(xx, zz, bias=True)[0, 1] / vx)
    a = float(zz.mean() - phi * xx.mean())
    ext = list(y)
    dl = d[-1]
    for _ in range(h):
        dl = a + phi * dl
        base = ext[len(ext) - m]
        if not np.isfinite(base):
            return np.nan
        ext.append(base + dl)
    return float(ext[-1])


def srw_damped_growth(y: np.ndarray, h: int, spec: L1Spec, m: int = SEASON) -> float:
    """0153-A1 GAP-3 candidate: y(T+h) = y(T+h-4k) * (1 + g~)^k, g~ = 0.5 * median of the last 4 YoY growth rates."""
    g = median_growth(y, m)
    return srw_growth_forecast(y, h, GROWTH_SHRINK * g if np.isfinite(g) else np.nan, m)


CANDIDATES = {"foster_sar1": foster_sar1, "srw_damped_growth": srw_damped_growth}


def mase(actual, forecast, scale) -> float:
    """Mean of |actual - forecast| / scale over the points given."""
    a, f, s = (np.asarray(v, dtype=float) for v in (actual, forecast, scale))
    return float(np.mean(np.abs(a - f) / s))


def quarter_origins(start, end, lag_days: int = 75) -> list[pd.Timestamp]:
    """0153-A1 GAP-8 (C10): one origin per calendar quarter at quarter end + ``lag_days``, for every origin in
    [start, end]."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    qe = pd.date_range(start - pd.Timedelta(days=lag_days + 92), end, freq="QE")
    return [d + pd.Timedelta(days=lag_days) for d in qe if start <= d + pd.Timedelta(days=lag_days) <= end]


# ------------------------------------------------------------------------------------------- point builder
def _pit_view(panel: pd.DataFrame, t: pd.Timestamp) -> pd.DataFrame:
    v = panel[panel["broadcast_ts"] <= t]
    return v.sort_values(["broadcast_ts", "version"]).drop_duplicates(["company", "qn"], keep="last")


def _members_at(membership: pd.DataFrame, d: pd.Timestamp) -> set:
    mm = membership[(membership["from_date"] <= d) & (membership["to_date"] >= d)]
    return set(mm["ticker"])


OP_PROFIT = "op_profit_pre_exc"     # 0153-A1 GAP-1 secondary target (owner 2026-12-08): pbeit + finance_costs


def fixed_basis(panel: pd.DataFrame, cutoff: pd.Timestamp = CUTOFF) -> tuple[pd.Series, dict]:
    """GAP-14 'fixed_first_filing' (owner 2026-12-08, B3). Per company, the basis of its FIRST in-sample filing (the
    earliest fiscal quarter it broadcast on or before ``cutoff``): 'consolidated' if that quarter has a consolidated
    row, else 'standalone'. Known at that first filing, so point-in-time. Returns ({company: basis}, report), the
    report counting companies whose filed bases later change (consolidated appears or disappears) - they are kept on
    the fixed basis. Panels without a ``basis`` column (synthetic) fall back to ``is_primary``."""
    if "basis" not in panel:
        comps = panel["company"].drop_duplicates()
        return pd.Series("primary", index=comps.values), {"companies": int(len(comps)), "basis_changed": 0,
                                                         "note": "no basis column; is_primary used"}
    ins = panel[panel["broadcast_ts"] <= cutoff]
    first_q = ins.groupby("company")["qn"].min()
    cons_q = ins[ins["basis"] == "consolidated"].groupby("company")["qn"].apply(set)
    out, changed = {}, []
    for c, q0 in first_q.items():
        cq = cons_q.get(c, set())
        b = "consolidated" if q0 in cq else "standalone"
        out[c] = b
        allq = set(ins.loc[ins["company"] == c, "qn"])
        if (b == "standalone" and cq) or (b == "consolidated" and (allq - cq)):
            changed.append(c)
    rep = {"companies": int(len(out)),
           "fixed_consolidated": int(sum(v == "consolidated" for v in out.values())),
           "fixed_standalone": int(sum(v == "standalone" for v in out.values())),
           "basis_changed": int(len(changed)), "basis_changed_companies": sorted(changed)[:200]}
    return pd.Series(out), rep


def _prepare(panel: pd.DataFrame, spec: L1Spec) -> pd.DataFrame:
    p = panel
    if spec.basis == "primary_only" and "is_primary" in p:
        p = p[p["is_primary"]]
    elif spec.basis == "fixed_first_filing":
        fb, _ = fixed_basis(p)
        if "basis" in p:
            p = p[p["basis"].to_numpy() == p["company"].map(fb).to_numpy()]
        elif "is_primary" in p:
            p = p[p["is_primary"]]
    if "is_financial" in p:
        p = p[~p["is_financial"].astype(bool)]           # amendment PR #221: financials excluded from L1
    if spec.target == OP_PROFIT and OP_PROFIT not in p and {"pbeit", "finance_costs"} <= set(p.columns):
        p = p.copy()
        p[OP_PROFIT] = p["pbeit"].astype(float) + p["finance_costs"].astype(float)   # NaN if either is NaN (C7)
    return p


def _forecast_points(panel: pd.DataFrame, spec: L1Spec, membership: pd.DataFrame | None) -> pd.DataFrame:
    """One row per (origin, company): every baseline's and the candidate's forecast of quarter L+h, L = latest quarter
    filed by the origin. Uses only rows with broadcast_ts <= origin. Reads no actual. ``f_base`` is the first
    baseline (kept for the single-baseline callers); ``f_<baseline>`` holds each."""
    spec.validate()
    p = _prepare(panel, spec)
    cand = CANDIDATES[spec.candidate]
    needs_growth = spec.candidate == "srw_damped_growth" or "srw_drift_growth" in spec.baselines
    rows = []
    for t in sorted(pd.Timestamp(o) for o in spec.origins):
        v = _pit_view(p, t)
        if spec.universe == "pit_nifty500":
            if membership is None:
                raise ValueError("universe 'pit_nifty500' needs a membership table")
            mem = _members_at(membership, t)
            v = v[v["symbol"].isin(mem)]
        for comp, g in v.groupby("company", sort=True):
            q0, q1 = int(g["qn"].min()), int(g["qn"].max())
            y = np.full(q1 - q0 + 1, np.nan)
            y[g["qn"].to_numpy() - q0] = g[spec.target].to_numpy(dtype=float)
            n_pairs = int(np.isfinite(seasonal_diffs(y)).sum())
            n_known = int(np.isfinite(y).sum())
            rec = {"company": comp, "origin": t, "last_qn": q1, "target_qn": q1 + spec.horizon,
                   "n_pairs": n_pairs, "n_known": n_known, "f_base": np.nan, "f_cand": np.nan, "scale": np.nan,
                   "nonpos_target": bool((y[np.isfinite(y)] <= 0).any()), "lost": None,
                   "drift_zero_nonpos_base": bool(needs_growth and growth_drift(y)[1])}
            for b in spec.baselines:
                rec[f"f_{b}"] = np.nan
            if n_pairs < spec.min_pairs or n_known < spec.min_quarters:
                rec["lost"] = "insufficient_history"
            elif needs_growth and not np.isfinite(median_growth(y)):
                rec["lost"] = "lost_drift_history"
            else:
                rec["scale"] = insample_scale(y)
                for b in spec.baselines:
                    rec[f"f_{b}"] = baseline_forecast(b, y, spec.horizon, spec)
                rec["f_base"] = rec[f"f_{spec.baselines[0]}"]
                rec["f_cand"] = cand(y, spec.horizon, spec)
                if not all(np.isfinite(rec[f"f_{b}"]) for b in spec.baselines):
                    rec["lost"] = "base_quarter_gap"
                elif not np.isfinite(rec["f_cand"]):
                    rec["lost"] = "candidate_no_forecast"
                elif not (rec["scale"] > 0):
                    rec["lost"] = "scale_zero"
            rows.append(rec)
    out = pd.DataFrame(rows)
    if len(out):
        y_, q_ = out["target_qn"] // 4, out["target_qn"] % 4
        out["target_quarter_end"] = pd.to_datetime(
            pd.DataFrame({"year": y_, "month": q_ * 3 + 3, "day": 1})) + pd.offsets.MonthEnd(0)
    return out


def _attach_actuals(points: pd.DataFrame, panel: pd.DataFrame, spec: L1Spec,
                    cutoff: pd.Timestamp = CUTOFF) -> pd.DataFrame:
    """Actual of each target quarter: its first filing, or its latest version known by the cutoff. Points whose
    actual is not known by the cutoff are marked 'censored_at_cutoff'; a filed quarter with a NaN target is
    'actual_gap'; an unfiled quarter is 'actual_not_filed'. ``cutoff`` is the module CUTOFF except for the one
    sealed holdout read (0153-A1 C9)."""
    cutoff = pd.Timestamp(cutoff)
    p = _prepare(panel, spec)
    p = p[p["broadcast_ts"] <= cutoff] if spec.actual_version == "latest_by_cutoff" else p
    srt = p.sort_values(["broadcast_ts", "version"])
    keep = "first" if spec.actual_version == "first" else "last"
    act = srt.drop_duplicates(["company", "qn"], keep=keep)[["company", "qn", spec.target, "broadcast_ts"]]
    act = act.rename(columns={"qn": "target_qn", spec.target: "actual", "broadcast_ts": "actual_known_at"})
    out = points.merge(act, on=["company", "target_qn"], how="left")
    lost = out["lost"].copy()
    free = lost.isna()
    lost[free & out["actual_known_at"].isna()] = "actual_not_filed"
    free = lost.isna()
    lost[free & (out["actual_known_at"] > cutoff)] = "censored_at_cutoff"
    free = lost.isna()
    lost[free & out["actual"].isna()] = "actual_gap"
    out["lost"] = lost
    return out


# ---------------------------------------------------------------------------------------------- statistics
def _aggregate(per_company: np.ndarray, sums: np.ndarray, counts: np.ndarray, how: str) -> float:
    if how == "pooled_mean":
        return float(sums.sum() / counts.sum())
    if how == "mean_of_company_mase":
        return float(per_company.mean())
    return float(np.median(per_company))


def _ratio_stats(eb_c, ec_c, sb, sc, cnt, spec: L1Spec, idx) -> dict:
    mb = _aggregate(eb_c, sb, cnt, spec.aggregation)
    mc = _aggregate(ec_c, sc, cnt, spec.aggregation)
    imp = (1 - mc / mb) if spec.improvement_kind == "relative" else (mb - mc)
    rec = {"mase_base": mb, "mase_cand": mc, "ratio": (mc / mb) if mb else None, "improvement": float(imp),
           "point_bar": bool(imp >= KILL_IMPROVEMENT)}
    if idx is not None:
        if spec.aggregation == "pooled_mean":
            rb = sb[idx].sum(axis=1) / cnt[idx].sum(axis=1)
            rc = sc[idx].sum(axis=1) / cnt[idx].sum(axis=1)
        elif spec.aggregation == "mean_of_company_mase":
            rb, rc = eb_c[idx].mean(axis=1), ec_c[idx].mean(axis=1)
        else:
            rb, rc = np.median(eb_c[idx], axis=1), np.median(ec_c[idx], axis=1)
        lo, hi = np.percentile(rc / rb, [2.5, 97.5])
        rec.update({"ratio_ci95": [float(lo), float(hi)], "ci_below_1": bool(hi < 1.0)})
        rec["passes"] = rec["point_bar"] and rec["ci_below_1"]
    else:
        rec["passes"] = rec["point_bar"]
    return rec


def _mase_stats(pts: pd.DataFrame, spec: L1Spec, *, unseal_token: str | None = None) -> dict:
    """MASE of every baseline and of the candidate on the common sample, and the verdict: the candidate must pass
    against EVERY baseline in ``spec.baselines`` (0153-A1 §2 point 1). Every date reaching the statistic passes the
    holdout guard: any origin, target quarter end or actual known_at after 2024-06-30 raises HoldoutViolation."""
    for col in ("origin", "target_quarter_end", "actual_known_at"):
        dates = pd.DatetimeIndex(pd.to_datetime(pts[col])).dropna()
        assert_pre_holdout(dates, unseal_token=unseal_token, what=f"L1 statistic input '{col}'")
    base_cols = {b: f"f_{b}" for b in spec.baselines if f"f_{b}" in pts}
    if not base_cols:                                    # single-baseline callers pass f_base only
        base_cols = {spec.baselines[0]: "f_base"}
    n_points_all = int(len(pts))
    under = 0
    if spec.aggregation != "pooled_mean" and len(pts):
        cnt_all = pts.groupby("company").size()
        under = int((cnt_all < spec.min_points_per_company).sum())
        pts = pts[pts["company"].isin(cnt_all[cnt_all >= spec.min_points_per_company].index)]
    if pts.empty:
        return {"n_points": 0, "n_points_before_company_minimum": n_points_all, "n_companies": 0,
                "companies_under_min_points": under, "mase_base": None, "mase_cand": None, "improvement": None,
                "passes": False, "by_baseline": {}}
    comp = pts["company"]
    g_c = ((pts["actual"] - pts["f_cand"]).abs() / pts["scale"]).groupby(comp)
    sc, cnt, ec_c = g_c.sum().to_numpy(), g_c.size().to_numpy(dtype=float), g_c.mean().to_numpy()
    idx = None
    if spec.inference == "company_block_bootstrap":
        rng = np.random.default_rng(spec.boot_seed)
        idx = rng.integers(0, len(ec_c), size=(spec.n_boot, len(ec_c)))   # one draw, shared by every baseline
    by = {}
    for b, col in base_cols.items():
        g_b = ((pts["actual"] - pts[col]).abs() / pts["scale"]).groupby(comp)
        by[b] = _ratio_stats(g_b.mean().to_numpy(), ec_c, g_b.sum().to_numpy(), sc, cnt, spec, idx)
    first = by[next(iter(by))]
    return {"n_points": int(len(pts)), "n_points_before_company_minimum": n_points_all,
            "n_companies": int(comp.nunique()), "companies_under_min_points": under,
            "n_unique_targets": int(pts[["company", "target_qn"]].drop_duplicates().shape[0]),
            "mase_base": first["mase_base"], "mase_cand": first["mase_cand"], "improvement": first["improvement"],
            "by_baseline": by, "passes": bool(all(r["passes"] for r in by.values()))}


def _per_year(pts: pd.DataFrame, spec: L1Spec, unseal_token: str | None) -> dict:
    """Reported only, no pass role (0153-A1 GAP-15): the point ratio R per calendar year of the origin."""
    pt = dataclasses.replace(spec, inference="point_only", n_boot=0)
    out = {}
    for y, g in pts.groupby(pd.to_datetime(pts["origin"]).dt.year):
        s = _mase_stats(g, pt, unseal_token=unseal_token)
        out[int(y)] = {**{b: r["ratio"] for b, r in s["by_baseline"].items()}, "n_points": s["n_points"]}
    return out


def _window(pts: pd.DataFrame, spec: L1Spec, start: pd.Timestamp) -> pd.DataFrame:
    col = "origin" if spec.window_on == "origin" else "target_quarter_end"
    return pts[pd.to_datetime(pts[col]) >= start]


def _counts(pts: pd.DataFrame, spec: L1Spec) -> dict:
    """0153-A1 C11: points each model alone could forecast, points lost by reason, non-positive companies."""
    if pts.empty:
        return {"points_total": 0}
    out = {"points_total": int(len(pts)),
           "points_lost_by_reason": {k: int(v) for k, v in pts["lost"].fillna("evaluated").value_counts().items()},
           "points_candidate_could_forecast": int(np.isfinite(pts["f_cand"]).sum()),
           "companies_with_nonpositive_target": int(pts.loc[pts["nonpos_target"], "company"].nunique()),
           # owner 2026-12-08 (B3): points whose growth drift was set to 0 because a base was <= 0
           "points_drift_zero_nonpos_base": int(pts["drift_zero_nonpos_base"].sum())
           if "drift_zero_nonpos_base" in pts else 0}
    for b in spec.baselines:
        out[f"points_{b}_could_forecast"] = int(np.isfinite(pts[f"f_{b}"]).sum())
    return out


def _evaluate(panel, spec, membership, unseal_token=None, *, cutoff=CUTOFF, windows=None) -> dict:
    pts = _attach_actuals(_forecast_points(panel, spec, membership), panel, spec, cutoff)
    lost = pts["lost"].fillna("evaluated").value_counts().to_dict()
    ok = pts[pts["lost"].isna()]
    res = {"spec": {k: (str(v) if k != "origins" else [str(pd.Timestamp(o).date()) for o in v])
                    for k, v in spec.__dict__.items()},
           "point_accounting": {k: int(v) for k, v in lost.items()},
           "lost_to_interior_gaps": int(lost.get("base_quarter_gap", 0) + lost.get("actual_gap", 0)
                                        + lost.get("actual_not_filed", 0)),
           "counts": _counts(pts, spec)}
    windows = windows or {"primary_from_2018": PRIMARY_START, "with_2017": ALSO_2017_START}
    for name, start in windows.items():
        w = _window(ok, spec, start)
        res[name] = _mase_stats(w, spec, unseal_token=unseal_token)
        res[name]["per_year_ratio"] = _per_year(w, spec, unseal_token) if len(w) else {}
    # amendment 2026-11-30: 2017 cannot rescue a result; the verdict is the first window's alone
    res["verdict"] = "PASS" if res[next(iter(windows))]["passes"] else "FAIL"
    bar = f"{spec.improvement_kind} MASE improvement >= {KILL_IMPROVEMENT}"
    if spec.inference == "company_block_bootstrap":
        bar += " and company-block bootstrap 95% upper bound of R < 1.00"
    res["kill_bar"] = f"{bar}, against every baseline in {list(spec.baselines)}"
    return res


def run_l1(panel: pd.DataFrame, spec: L1Spec, *, membership: pd.DataFrame | None,
           prereg_path: Path | str = PREREG_0153, a1_path: Path | str = PREREG_A1,
           unseal_token: str | None = None) -> dict:
    """The only public entry that computes forecasts and metrics on one spec. A real panel needs 0153 AND 0153-A1
    signed (C8) and a spec equal to 0153-A1's frozen values (``a1_spec``) for one of its targets and horizons."""
    if not is_synthetic(panel):
        require_signed(prereg_path)
        require_signed(a1_path)
        check_a1_spec(spec)
    return _evaluate(panel, spec, membership, unseal_token)


# ----------------------------------------------------------------------------------------- 0153-A1 frozen
A1_TARGETS = ("revenue_ops", OP_PROFIT)        # GAP-1: primary, secondary (no rescue)
A1_HORIZONS = (1, 4)                           # GAP-2: primary, reported (no rescue)
A1_VERDICT = ("revenue_ops", 1)                # the verdict is this pair's alone
A1_DEV_ORIGINS = ("2017-01-01", str(CUTOFF.date()))       # GAP-8/11: with-2017 report; primary from 2018
A1_HOLDOUT_ORIGINS = ("2024-07-01", "2026-06-30")         # GAP-12
A1_HOLDOUT_CUTOFF = pd.Timestamp("2026-09-30")            # GAP-12 [proposed]
A1_TOKEN = "0153-A1"                                      # GAP-12 [proposed]
A1_HOLDOUT_UNSEAL = "AMD-2026-12-0153-A1"                 # the same token in nq.research.holdout's format
A1_DIR = ROOT / "diagnostics" / "research" / "2026-12_0153_l1_harness"
A1_HOLDOUT_SEAL = A1_DIR / "holdout_read_0153-A1.json"
A1_DEV_RECORD = A1_DIR / "dev_verdict_0153-A1.json"


def a1_spec(target: str = "revenue_ops", horizon: int = 1, origins=None) -> L1Spec:
    """0153-A1's frozen values (§3, §4). ``origins`` defaults to the development origins."""
    if target not in A1_TARGETS or horizon not in A1_HORIZONS:
        raise ValueError(f"0153-A1 registers targets {A1_TARGETS} and horizons {A1_HORIZONS} only")
    if origins is None:
        origins = quarter_origins(*A1_DEV_ORIGINS)
    return L1Spec(target=target, horizon=horizon, candidate="srw_damped_growth", drift=GROWTH_DRIFT,
                  mase_scale="insample_snaive_m4", aggregation="median_of_company_mase", improvement_kind="relative",
                  origins=tuple(pd.Timestamp(o) for o in origins), actual_version="first", min_pairs=1,
                  window_on="origin", universe="pit_nifty500", basis="fixed_first_filing",
                  baselines=("srw_nodrift", "srw_drift_growth"), min_quarters=12, min_points_per_company=4,
                  inference="company_block_bootstrap", n_boot=10_000, boot_seed=20261207)


def check_a1_spec(spec: L1Spec) -> None:
    """Refuse any real-data spec that is not 0153-A1's (C8): its targets, horizons, development or holdout origins."""
    if spec.target not in A1_TARGETS or spec.horizon not in A1_HORIZONS or spec not in (
            a1_spec(spec.target, spec.horizon, quarter_origins(*A1_DEV_ORIGINS)),
            a1_spec(spec.target, spec.horizon, quarter_origins(*A1_HOLDOUT_ORIGINS))):
        raise L1Locked("the spec differs from 0153-A1's frozen values (a1_spec); a real panel runs only the signed "
                       "specification")


def _has_target(panel: pd.DataFrame, tgt: str) -> bool:
    return tgt in panel or (tgt == OP_PROFIT and {"pbeit", "finance_costs"} <= set(panel.columns))


def run_a1(panel: pd.DataFrame, *, membership: pd.DataFrame | None, prereg_path: Path | str = PREREG_0153,
           a1_path: Path | str = PREREG_A1, record_path: Path | str | None = None, _spec_fn=None) -> dict:
    """Development run of 0153-A1 (C7): both targets x both horizons; verdict from (revenue_ops, h=1) only. A real
    panel needs both pre-registrations signed. ``record_path`` writes the development verdict the holdout read needs.
    ``_spec_fn`` (synthetic panels only) replaces ``a1_spec`` for the planted check."""
    if not is_synthetic(panel):
        require_signed(prereg_path)
        require_signed(a1_path)
        if _spec_fn is not None:
            raise L1Locked("a real panel runs 0153-A1's frozen spec only")
    spec_fn = _spec_fn or a1_spec
    out = {"runs": {}}
    for tgt in A1_TARGETS:
        for hz in A1_HORIZONS:
            key = f"{tgt}|h{hz}"
            out["runs"][key] = (_evaluate(panel, spec_fn(tgt, hz), membership) if _has_target(panel, tgt)
                                else {"skipped": f"panel has no {tgt}"})
    v = out["runs"][f"{A1_VERDICT[0]}|h{A1_VERDICT[1]}"]
    out["verdict"] = v.get("verdict", "FAIL")
    out["verdict_from"] = f"{A1_VERDICT[0]}, h={A1_VERDICT[1]}, primary window from 2018 (others cannot rescue)"
    if record_path is not None:
        Path(record_path).parent.mkdir(parents=True, exist_ok=True)
        Path(record_path).write_text(json.dumps({"id": A1_TOKEN, "verdict": out["verdict"],
                                                 "synthetic": is_synthetic(panel)}, indent=1) + "\n",
                                     encoding="utf-8")
    return out


def holdout_read_a1(panel: pd.DataFrame, *, membership: pd.DataFrame | None, token: str,
                    dev_record: Path | str = A1_DEV_RECORD, seal_path: Path | str = A1_HOLDOUT_SEAL,
                    prereg_path: Path | str = PREREG_0153, a1_path: Path | str = PREREG_A1, _spec=None) -> dict:
    """The ONE sealed holdout read of 0153-A1 (C9): token '0153-A1', origins 2024-07-01..2026-06-30, actuals known by
    2026-09-30, same spec and pass rule, (revenue_ops, h=1). Needs a recorded development PASS; writes a seal record
    first and refuses a second read. ``_spec`` (synthetic panels only) replaces the frozen spec."""
    if token != A1_TOKEN:
        raise L1Locked(f"holdout read needs token {A1_TOKEN!r}")
    if not is_synthetic(panel):
        require_signed(prereg_path)
        require_signed(a1_path)
        if _spec is not None:
            raise L1Locked("a real panel runs 0153-A1's frozen spec only")
    seal_path, dev_record = Path(seal_path), Path(dev_record)
    if seal_path.exists():
        raise L1Locked(f"0153-A1 holdout already read ({seal_path.name}); a second read is refused")
    if not dev_record.exists():
        raise L1Locked("no recorded development verdict; the holdout is read only after a development PASS")
    dev = json.loads(dev_record.read_text(encoding="utf-8"))
    if dev.get("synthetic") != is_synthetic(panel):
        raise L1Locked("the development record and this panel differ in kind (synthetic vs real)")
    if dev.get("verdict") != "PASS":
        raise L1Locked(f"development verdict is {dev.get('verdict')!r}: a development KILL is final, holdout unread")
    spec = _spec or a1_spec(*A1_VERDICT, origins=quarter_origins(*A1_HOLDOUT_ORIGINS))
    seal_path.parent.mkdir(parents=True, exist_ok=True)
    seal_path.write_text(json.dumps({"id": A1_TOKEN, "read_at": pd.Timestamp.now(tz="UTC").isoformat(),
                                     "synthetic": is_synthetic(panel)}, indent=1) + "\n", encoding="utf-8")
    res = _evaluate(panel, spec, membership, A1_HOLDOUT_UNSEAL, cutoff=A1_HOLDOUT_CUTOFF,
                    windows={"holdout": pd.Timestamp(A1_HOLDOUT_ORIGINS[0])})
    res["label"] = "regime known (0153 §d); confirms a development PASS only"
    return res


# -------------------------------------------------------------------------------------------- synthetic
def make_synthetic_panel(*, phi: float, n_companies: int = 300, seed: int = 0, gap_rate: float = 0.03,
                         fin_share: float = 0.05, start_qn: int = 2010 * 4, end_qn: int = 2024 * 4,
                         growth: tuple | None = None) -> pd.DataFrame:
    """Panel with the real panel's key columns and a planted seasonal-difference AR(1) of coefficient ``phi``.
    phi > 0 is a signal the candidate can exploit; phi = 0 is a null (seasonal differences are i.i.d.).
    ``growth=(mean, company_sd, noise_sd[, rho])`` plants instead a multiplicative model y(t) = y(t-4) * (1 + mu_i(t)
    + e): a company drift mu_i(t), stationary N(mean, company_sd), AR(1) by quarter with coefficient rho (default 1,
    a constant drift). rho < 1 makes the trailing drift only partly persist, so damping it is right: the
    damped-growth candidate's planted signal. mean = company_sd = 0 is its null (growth is pure noise, the no-drift
    walk is optimal). ``phi`` is then ignored."""
    rng = np.random.default_rng(seed)
    qns = np.arange(start_qn, end_qn + 1)
    rows = []
    for i in range(n_companies):
        level = rng.uniform(50, 500)
        season = rng.normal(0, 0.15 * level, 4)
        y = np.empty(len(qns))
        if growth is None:
            y[:4] = level + season
            mu = rng.normal(0.01 * level, 0.01 * level)
            sig = rng.uniform(0.05, 0.15) * level
            d_prev = mu
            for j in range(4, len(qns)):
                d = mu + phi * (d_prev - mu) + rng.normal(0, sig)
                y[j] = y[j - 4] + d
                d_prev = d
        else:
            g_mean, g_sd, e_sd, rho = (tuple(growth) + (1.0,))[:4]
            y[:4] = level + np.abs(season)
            mu_i = rng.normal(g_mean, g_sd)
            for j in range(4, len(qns)):
                mu_i = g_mean + rho * (mu_i - g_mean) + rng.normal(0, g_sd * np.sqrt(1 - rho ** 2))
                y[j] = y[j - 4] * max(1.0 + mu_i + rng.normal(0, e_sd), 0.05)
        y[rng.random(len(qns)) < gap_rate] = np.nan
        comp = f"SYN{i:05d}"
        fin = rng.random() < fin_share
        for q, val in zip(qns, y):
            qend = pd.Timestamp(year=int(q // 4), month=int(q % 4) * 3 + 3, day=1) + pd.offsets.MonthEnd(0)
            rows.append({"company": comp, "symbol": comp, "qn": int(q), "fiscal_quarter_end": qend,
                         "broadcast_ts": qend + pd.Timedelta(days=int(rng.integers(25, 61)), hours=16),
                         "version": 0, "is_primary": True, "is_financial": fin, "synthetic_earnings": val})
    df = pd.DataFrame(rows)
    df.attrs["nq_l1_synthetic"] = _SYNTHETIC
    return df


def synthetic_spec(origins) -> L1Spec:
    """Placeholder values for the original synthetic check ONLY (foster_sar1 against the additive-drift walk)."""
    return L1Spec(target="synthetic_earnings", horizon=1, candidate="foster_sar1", drift="expanding_mean",
                  mase_scale="insample_snaive_m4", aggregation="pooled_mean", improvement_kind="relative",
                  origins=tuple(origins), actual_version="first", min_pairs=8, window_on="origin",
                  universe="all_filers", basis="primary_only", baselines=("srw_drift",), min_quarters=0,
                  min_points_per_company=1, inference="point_only", n_boot=0, boot_seed=0)


def synthetic_a1_spec(target: str = "revenue_ops", horizon: int = 1, origins=None, n_boot: int = 2_000) -> L1Spec:
    """0153-A1's spec with all filers (no membership) and a smaller bootstrap: the planted-signal / planted-null check
    of the A1 harness, on a synthetic panel whose series is named ``target`` (see ``synthetic_a1_panel``)."""
    return dataclasses.replace(a1_spec(target, horizon, origins), universe="all_filers", n_boot=n_boot)


def synthetic_a1_panel(**kw) -> pd.DataFrame:
    """``make_synthetic_panel`` with its series named revenue_ops, the 0153-A1 primary target."""
    p = make_synthetic_panel(**kw)
    out = p.rename(columns={"synthetic_earnings": "revenue_ops"})
    out.attrs["nq_l1_synthetic"] = _SYNTHETIC
    return out


def synthetic_origins() -> list[pd.Timestamp]:
    """Each quarter end + 75 days, from 2017Q1 while the origin is on or before the cutoff."""
    return quarter_origins("2017-01-01", CUTOFF)


# ------------------------------------------------------------------------------------------- readiness
def readiness_counts(panel: pd.DataFrame, membership: pd.DataFrame | None,
                     targets=("pat", "core_pat", "adj_core_eps")) -> dict:
    """Data-readiness counts on the real panel. Reads the presence of rows, timestamps and values, never a value.
    Scope: fiscal quarters ending 2017-01-01..2024-06-30, primary basis; L1 universe excludes financials."""
    qe = pd.to_datetime(panel["fiscal_quarter_end"])
    scope = panel[(qe >= ALSO_2017_START) & (qe <= CUTOFF)]
    prim = scope[scope["is_primary"]] if "is_primary" in scope else scope
    l1 = prim[~prim["is_financial"].astype(bool)]
    year = pd.to_datetime(l1["fiscal_quarter_end"]).dt.year
    out: dict = {"scope": {"quarter_end_from": "2017-01-01", "quarter_end_to": str(CUTOFF.date()),
                           "basis": "primary", "financials": "excluded (L1 universe)"},
                 "by_year": {}}
    cq = l1.drop_duplicates(["company", "qn"])
    cq_year = pd.to_datetime(cq["fiscal_quarter_end"]).dt.year
    # company-span missing quarters (quarters before a company's first filing are not gaps)
    span = cq.groupby("company")["qn"].agg(["min", "max"])
    filed = set(zip(cq["company"], cq["qn"]))
    gaps = [(c, q) for c, r in span.iterrows() for q in range(int(r["min"]), int(r["max"]) + 1)
            if (c, q) not in filed]
    gap_year = pd.Series([q // 4 for _, q in gaps], dtype="int64")          # qn // 4 = calendar year
    span_year = pd.Series([q // 4 for _, r in span.iterrows() for q in range(int(r["min"]), int(r["max"]) + 1)],
                          dtype="int64")
    # PIT Nifty 500 member-quarters. A filing counts whenever it was broadcast; whether it was known by the cutoff
    # is a separate status, so a quarter filed in July 2024 is not called missing.
    mem_rows, all_members = [], {}
    if membership is not None:
        sym2comp = scope.drop_duplicates("symbol").set_index("symbol")["company"]
        fin_comp = set(scope.loc[scope["is_financial"].astype(bool), "company"])
        first_q = cq.groupby("company")["qn"].min()
        by_cutoff = set(zip(cq.loc[cq["broadcast_ts"] <= CUTOFF, "company"], cq.loc[cq["broadcast_ts"] <= CUTOFF,
                                                                                    "qn"]))
        for d in pd.date_range("2017-01-01", CUTOFF, freq="QE"):
            q = d.year * 4 + (d.month - 1) // 3
            members = sorted(_members_at(membership, d))
            all_members[d.year] = all_members.get(d.year, 0) + len(members)
            for s in members:
                c = sym2comp.get(s)
                if c in fin_comp:
                    continue
                if c is None:
                    st = "never_files"
                elif (c, q) in filed:
                    st = "filed_known_by_cutoff" if (c, q) in by_cutoff else "filed_after_cutoff"
                elif q < first_q[c]:
                    st = "before_first_filing"
                else:
                    st = "interior_missing"
                mem_rows.append((d.year, st))
    mem = pd.DataFrame(mem_rows, columns=["year", "status"])

    def _mem(sub: pd.DataFrame) -> dict:
        vc = {k: int(v) for k, v in sub["status"].value_counts().items()}
        n = int(sum(vc.values()))
        miss = sum(vc.get(k, 0) for k in ("before_first_filing", "interior_missing", "never_files"))
        return {"member_quarters": n, "member_quarters_status": vc,
                "member_missing_rate": miss / n if n else None,
                "member_interior_missing_rate": vc.get("interior_missing", 0) / n if n else None}

    def _span(mask_year) -> dict:
        n_span, n_gap = int(mask_year(span_year).sum()), int(mask_year(gap_year).sum())
        return {"span_quarters": n_span, "span_missing_quarters": n_gap,
                "span_missing_rate": (n_gap / n_span) if n_span else None}

    def _block(rows: pd.DataFrame, cqs: pd.DataFrame, prim_rows: pd.DataFrame) -> dict:
        return {"companies": int(rows["company"].nunique()),
                "companies_incl_financials": int(prim_rows["company"].nunique()),
                "company_quarters": int(len(cqs)),
                "filing_rows": int(len(rows)),
                "revision_rows": int((rows["version"] > 0).sum()),
                "pit_known_at_share": float(rows["broadcast_ts"].notna().mean()),
                "known_by_cutoff_share": float((rows["broadcast_ts"] <= CUTOFF).mean()),
                "target_presence_share": {t: float(cqs[t].notna().mean()) for t in targets if t in cqs}}

    prim_year = pd.to_datetime(prim["fiscal_quarter_end"]).dt.year
    for y in sorted(set(year)):
        rec = _block(l1[year == y], cq[cq_year == y], prim[prim_year == y])
        rec.update(_span(lambda s, y=y: s == y))
        if len(mem):
            rec.update(_mem(mem[mem["year"] == y]))
        out["by_year"][int(y)] = rec
    for key, y0 in (("total_with_2017", 2017), ("total_primary_from_2018", 2018)):
        rec = _block(l1[year >= y0], cq[cq_year >= y0], prim[prim_year >= y0])
        rec.update(_span(lambda s, y0=y0: s >= y0))
        if len(mem):
            rec.update(_mem(mem[mem["year"] >= y0]))
        out[key] = rec
    # anchor: member-quarters with financials, to compare with 2026-11_phase0_closeout.md section B
    # (2018: 1,964; 2019: 1,993; 2023: 1,998)
    out["anchor_member_quarters_incl_financials"] = {int(k): int(v) for k, v in sorted(all_members.items())}
    return out


# ------------------------------------------------------------------------------------------- power check (B3)
POWER_N_COMPANIES = 2215        # readiness.json total_primary_from_2018 companies (measured 2026-12-08)
POWER_GAP_RATE = 0.0774         # readiness.json total_primary_from_2018 span_missing_rate (measured)


def power_check(strengths, *, n_sims: int = 20, n_companies: int = POWER_N_COMPANIES,
                gap_rate: float = POWER_GAP_RATE, rho: float = 0.7, noise_sd: float = 0.02, n_boot: int = 1_000,
                seed: int = 0) -> dict:
    """Owner 2026-12-08 (B3): the smallest true MASE improvement 0153-A1 detects with 80% power under the
    both-baselines rule, on synthetic panels shaped like the real data (company count and missing-quarter rate
    measured in readiness.json). The planted model is the A1 signal family: company drift N(0, s) by quarter, AR(1)
    coefficient ``rho``, noise ``noise_sd``; the strength s is swept. For each s: power = share of ``n_sims`` panels
    whose primary-window verdict is PASS (R <= 0.95 AND bootstrap upper < 1.00, against BOTH baselines); the true
    improvement = the mean over the panels of min over the baselines of (1 - R) [the pooled point estimate over
    n_sims x n_companies companies stands in for the population value]. Synthetic only: no real value is read."""
    out = {"n_companies": n_companies, "gap_rate": gap_rate, "rho": rho, "noise_sd": noise_sd, "n_sims": n_sims,
           "n_boot": n_boot, "seed": seed, "rows": []}
    for s in strengths:
        imps, passes, rb = [], [], {}
        for k in range(n_sims):
            p = synthetic_a1_panel(phi=0, seed=seed + 1000 * k + int(round(s * 1e4)), n_companies=n_companies,
                                   gap_rate=gap_rate, growth=(0.0, float(s), noise_sd, rho))
            spec = synthetic_a1_spec("revenue_ops", 1, n_boot=n_boot)
            r = _evaluate(p, spec, None)["primary_from_2018"]
            by = r["by_baseline"]
            imps.append(min(1.0 - v["ratio"] for v in by.values()))
            passes.append(bool(r["passes"]))
            for b, v in by.items():
                rb.setdefault(b, []).append(v["ratio"])
        out["rows"].append({"strength": float(s), "true_improvement": float(np.mean(imps)),
                            "improvement_sd": float(np.std(imps)), "power": float(np.mean(passes)),
                            "mean_ratio_by_baseline": {b: float(np.mean(v)) for b, v in rb.items()}})
    ok = [r for r in out["rows"] if r["power"] >= 0.8]
    out["min_true_improvement_80pct_power"] = min((r["true_improvement"] for r in ok), default=None)
    return out
