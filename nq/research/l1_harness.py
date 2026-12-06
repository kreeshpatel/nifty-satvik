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

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from nq.research.holdout import TRAIN_END, assert_pre_holdout

ROOT = Path(__file__).resolve().parents[2]
PREREG_0153 = ROOT / "diagnostics" / "research" / "preregistry" / "0153-company-engine.md"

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
@dataclass(frozen=True)
class L1Spec:
    """Every choice 0153 leaves open (README GAPS). No defaults on purpose: a real run needs the owner's values."""
    target: str              # GAP-1  panel column forecast
    horizon: int             # GAP-2  quarters after the last quarter known at the origin
    candidate: str           # GAP-3  key of CANDIDATES
    drift: str               # GAP-4  'expanding_mean' | 'last4_mean'
    mase_scale: str          # GAP-5  'insample_snaive_m4'
    aggregation: str         # GAP-6  'pooled_mean' | 'mean_of_company_mase'
    improvement_kind: str    # GAP-7  'relative' | 'absolute'
    origins: tuple           # GAP-8  forecast origin timestamps
    actual_version: str      # GAP-9  'first' | 'latest_by_cutoff'
    min_pairs: int           # GAP-10 known seasonal pairs needed before a company is forecast
    window_on: str           # GAP-11 'origin' | 'target_quarter_end'
    universe: str            # GAP-13 'pit_nifty500' | 'all_filers'
    basis: str               # GAP-14 'primary_only'

    def validate(self) -> None:
        checks = {
            "drift": ("expanding_mean", "last4_mean"), "mase_scale": ("insample_snaive_m4",),
            "aggregation": ("pooled_mean", "mean_of_company_mase"), "improvement_kind": ("relative", "absolute"),
            "actual_version": ("first", "latest_by_cutoff"), "window_on": ("origin", "target_quarter_end"),
            "universe": ("pit_nifty500", "all_filers"), "basis": ("primary_only",),
        }
        for f, ok in checks.items():
            if getattr(self, f) not in ok:
                raise ValueError(f"L1Spec.{f}={getattr(self, f)!r}; allowed {ok}")
        if self.candidate not in CANDIDATES:
            raise ValueError(f"L1Spec.candidate={self.candidate!r}; registered {sorted(CANDIDATES)}")
        if self.horizon < 1 or self.min_pairs < 1 or not self.origins:
            raise ValueError("L1Spec: horizon >= 1, min_pairs >= 1 and at least one origin are required")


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


def srw_drift_forecast(y: np.ndarray, h: int, drift: float, m: int = SEASON) -> float:
    """Seasonal random walk with drift: y(T+h) = y(T+h-m*k) + k*drift, k = floor((h-1)/m) + 1, T = last index."""
    k = (h - 1) // m + 1
    j = len(y) - 1 + h - m * k
    if j < 0 or not np.isfinite(y[j]) or not np.isfinite(drift):
        return np.nan
    return float(y[j] + k * drift)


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


CANDIDATES = {"foster_sar1": foster_sar1}


def mase(actual, forecast, scale) -> float:
    """Mean of |actual - forecast| / scale over the points given."""
    a, f, s = (np.asarray(v, dtype=float) for v in (actual, forecast, scale))
    return float(np.mean(np.abs(a - f) / s))


# ------------------------------------------------------------------------------------------- point builder
def _pit_view(panel: pd.DataFrame, t: pd.Timestamp) -> pd.DataFrame:
    v = panel[panel["broadcast_ts"] <= t]
    return v.sort_values(["broadcast_ts", "version"]).drop_duplicates(["company", "qn"], keep="last")


def _members_at(membership: pd.DataFrame, d: pd.Timestamp) -> set:
    mm = membership[(membership["from_date"] <= d) & (membership["to_date"] >= d)]
    return set(mm["ticker"])


def _prepare(panel: pd.DataFrame, spec: L1Spec) -> pd.DataFrame:
    p = panel
    if spec.basis == "primary_only" and "is_primary" in p:
        p = p[p["is_primary"]]
    if "is_financial" in p:
        p = p[~p["is_financial"].astype(bool)]           # amendment PR #221: financials excluded from L1
    return p


def _forecast_points(panel: pd.DataFrame, spec: L1Spec, membership: pd.DataFrame | None) -> pd.DataFrame:
    """One row per (origin, company): baseline and candidate forecasts of quarter L+h, L = latest quarter filed by
    the origin. Uses only rows with broadcast_ts <= origin. Reads no actual."""
    spec.validate()
    p = _prepare(panel, spec)
    cand = CANDIDATES[spec.candidate]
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
            rec = {"company": comp, "origin": t, "last_qn": q1, "target_qn": q1 + spec.horizon,
                   "n_pairs": n_pairs, "f_base": np.nan, "f_cand": np.nan, "scale": np.nan, "lost": None}
            if n_pairs < spec.min_pairs:
                rec["lost"] = "insufficient_history"
            else:
                rec["scale"] = insample_scale(y)
                rec["f_base"] = srw_drift_forecast(y, spec.horizon, drift_of(y, spec.drift))
                rec["f_cand"] = cand(y, spec.horizon, spec)
                if not np.isfinite(rec["f_base"]):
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


def _attach_actuals(points: pd.DataFrame, panel: pd.DataFrame, spec: L1Spec) -> pd.DataFrame:
    """Actual of each target quarter: its first filing, or its latest version known by the cutoff. Points whose
    actual is not known by the cutoff are marked 'censored_at_cutoff'; a filed quarter with a NaN target is
    'actual_gap'; an unfiled quarter is 'actual_not_filed'."""
    p = _prepare(panel, spec)
    p = p[p["broadcast_ts"] <= CUTOFF] if spec.actual_version == "latest_by_cutoff" else p
    srt = p.sort_values(["broadcast_ts", "version"])
    keep = "first" if spec.actual_version == "first" else "last"
    act = srt.drop_duplicates(["company", "qn"], keep=keep)[["company", "qn", spec.target, "broadcast_ts"]]
    act = act.rename(columns={"qn": "target_qn", spec.target: "actual", "broadcast_ts": "actual_known_at"})
    out = points.merge(act, on=["company", "target_qn"], how="left")
    lost = out["lost"].copy()
    free = lost.isna()
    lost[free & out["actual_known_at"].isna()] = "actual_not_filed"
    free = lost.isna()
    lost[free & (out["actual_known_at"] > CUTOFF)] = "censored_at_cutoff"
    free = lost.isna()
    lost[free & out["actual"].isna()] = "actual_gap"
    out["lost"] = lost
    return out


def _mase_stats(pts: pd.DataFrame, spec: L1Spec, *, unseal_token: str | None = None) -> dict:
    """MASE of baseline and candidate on the common sample. Every date reaching the statistic passes the holdout
    guard: any origin, target quarter end or actual known_at after 2024-06-30 raises HoldoutViolation."""
    for col in ("origin", "target_quarter_end", "actual_known_at"):
        dates = pd.DatetimeIndex(pd.to_datetime(pts[col])).dropna()
        assert_pre_holdout(dates, unseal_token=unseal_token, what=f"L1 statistic input '{col}'")
    if pts.empty:
        return {"n_points": 0, "n_companies": 0, "mase_base": None, "mase_cand": None, "improvement": None,
                "passes": False}
    eb = (pts["actual"] - pts["f_base"]).abs() / pts["scale"]
    ec = (pts["actual"] - pts["f_cand"]).abs() / pts["scale"]
    if spec.aggregation == "pooled_mean":
        mb, mc = float(eb.mean()), float(ec.mean())
    else:
        mb = float(eb.groupby(pts["company"]).mean().mean())
        mc = float(ec.groupby(pts["company"]).mean().mean())
    imp = (1 - mc / mb) if spec.improvement_kind == "relative" else (mb - mc)
    return {"n_points": int(len(pts)), "n_companies": int(pts["company"].nunique()),
            "n_unique_targets": int(pts[["company", "target_qn"]].drop_duplicates().shape[0]),
            "mase_base": mb, "mase_cand": mc, "improvement": float(imp),
            "passes": bool(imp >= KILL_IMPROVEMENT)}


def _window(pts: pd.DataFrame, spec: L1Spec, start: pd.Timestamp) -> pd.DataFrame:
    col = "origin" if spec.window_on == "origin" else "target_quarter_end"
    return pts[pd.to_datetime(pts[col]) >= start]


def _evaluate(panel, spec, membership, unseal_token=None) -> dict:
    pts = _attach_actuals(_forecast_points(panel, spec, membership), panel, spec)
    lost = pts["lost"].fillna("evaluated").value_counts().to_dict()
    ok = pts[pts["lost"].isna()]
    res = {"spec": {k: (str(v) if k != "origins" else [str(pd.Timestamp(o).date()) for o in v])
                    for k, v in spec.__dict__.items()},
           "point_accounting": {k: int(v) for k, v in lost.items()},
           "lost_to_interior_gaps": int(lost.get("base_quarter_gap", 0) + lost.get("actual_gap", 0)
                                        + lost.get("actual_not_filed", 0)),
           "primary_from_2018": _mase_stats(_window(ok, spec, PRIMARY_START), spec, unseal_token=unseal_token),
           "with_2017": _mase_stats(_window(ok, spec, ALSO_2017_START), spec, unseal_token=unseal_token)}
    # amendment 2026-11-30: 2017 cannot rescue a result; the verdict is the primary window's alone
    res["verdict"] = "PASS" if res["primary_from_2018"]["passes"] else "FAIL"
    res["kill_bar"] = f"{spec.improvement_kind} MASE improvement >= {KILL_IMPROVEMENT}"
    return res


def run_l1(panel: pd.DataFrame, spec: L1Spec, *, membership: pd.DataFrame | None,
           prereg_path: Path | str = PREREG_0153, unseal_token: str | None = None) -> dict:
    """The only public entry that computes forecasts and metrics. A real panel needs the signed pre-registration."""
    if not is_synthetic(panel):
        require_signed(prereg_path)
    return _evaluate(panel, spec, membership, unseal_token)


# -------------------------------------------------------------------------------------------- synthetic
def make_synthetic_panel(*, phi: float, n_companies: int = 300, seed: int = 0, gap_rate: float = 0.03,
                         fin_share: float = 0.05, start_qn: int = 2010 * 4, end_qn: int = 2024 * 4) -> pd.DataFrame:
    """Panel with the real panel's key columns and a planted seasonal-difference AR(1) of coefficient ``phi``.
    phi > 0 is a signal the candidate can exploit; phi = 0 is a null (seasonal differences are i.i.d.)."""
    rng = np.random.default_rng(seed)
    qns = np.arange(start_qn, end_qn + 1)
    rows = []
    for i in range(n_companies):
        level = rng.uniform(50, 500)
        season = rng.normal(0, 0.15 * level, 4)
        mu = rng.normal(0.01 * level, 0.01 * level)
        sig = rng.uniform(0.05, 0.15) * level
        y = np.empty(len(qns))
        y[:4] = level + season
        d_prev = mu
        for j in range(4, len(qns)):
            d = mu + phi * (d_prev - mu) + rng.normal(0, sig)
            y[j] = y[j - 4] + d
            d_prev = d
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
    """Placeholder values for the synthetic check ONLY. Not a proposal for the real run (README GAPS)."""
    return L1Spec(target="synthetic_earnings", horizon=1, candidate="foster_sar1", drift="expanding_mean",
                  mase_scale="insample_snaive_m4", aggregation="pooled_mean", improvement_kind="relative",
                  origins=tuple(origins), actual_version="first", min_pairs=8, window_on="origin",
                  universe="all_filers", basis="primary_only")


def synthetic_origins() -> list[pd.Timestamp]:
    """Each quarter end + 75 days, from 2017Q1 while the origin is on or before the cutoff."""
    qe = pd.date_range("2017-01-01", "2024-06-30", freq="QE")
    return [d + pd.Timedelta(days=75) for d in qe if d + pd.Timedelta(days=75) <= CUTOFF]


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
