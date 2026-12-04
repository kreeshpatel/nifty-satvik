"""MEASUREMENT (IDEA-33): how much the swing book and study 0001 depend on fills at a price-band lock.

Method: diagnostics/research/2026-12_circuit_lock/METHOD.md (committed before any outcome, 9026b10).

    NQ_PR_DIR=<checkout>/.cache/bhavcopy/raw python pipelines/diagnostics/diag_circuit_lock_2026_12.py [part ...]
    parts: locks swing_file live swing 0001   (default: all)

No trial counter moves; no engine or live code changes. The swing counterfactuals run on prices cut at 2024-06-30
(nq.lab, asserted) through the engine's own pretrade_refusal hook (entries) and a patched IN-MEMORY copy of
scripts/run_bhanushali_weekly_rank.py (one insertion, exits). 0001 runs a patched in-memory copy of
nq/engine/rebalance_book.py (one insertion). Outputs: diagnostics/research/2026-12_circuit_lock/*.json|csv.
"""
from __future__ import annotations

import json
import os
import sys
import time
import types
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("NQ_ROOT") or Path(__file__).resolve().parents[2])
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics"),
                str(ROOT / "pipelines" / "research")]
import circuit_lock_2026_12 as CL  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "2026-12_circuit_lock"
LO, HI = pd.Timestamp("2019-01-01"), pd.Timestamp("2024-06-30")      # swing entry window (sealed rule)
CACHE = Path(os.environ.get("NQ_LOCK_CACHE", "")) if os.environ.get("NQ_LOCK_CACHE") else None
ANCHOR_UNC_TRADES = 655                 # 2026-12_fill_vs_stop.md:52 (uncapped 2017-24, pre-guard)
ANCHOR_CAP = (80, 23.02)                # card_stop_backtest.json 2019_2024 engine: trades, pre-tax CAGR %
ANCHOR_0001 = (21.73, 1.130)


def dump(name: str, obj) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1, default=str) + "\n", encoding="utf-8")


def load_locks() -> tuple[pd.DataFrame, CL.Locks]:
    if CACHE and CACHE.exists():
        t = pd.read_parquet(CACHE)
    else:
        t = CL.lock_table(pr_from="2017-01-01")
        if CACHE:
            t.to_parquet(CACHE)
    return t, CL.Locks(t)


# ------------------------------------------------------------------------------------------------ part: locks
def part_locks(t: pd.DataFrame) -> dict:
    res = {"rows_with_any_flag": int(len(t)),
           "by_source": {s: {k: int(g[k].sum()) for k in ("l_full", "u_full", "l_open", "u_open")}
                         for s, g in t.groupby("source")},
           "validation_vs_nse_band_hitters": CL.validate(t)}
    # artifact 7: PR-zip prices vs bhavcopy on an overlap window (same exchange, different file)
    lo, hi = "2019-01-01", "2019-06-30"
    a = CL.flag(CL.raw_prices(lo, hi))
    b = CL.flag(CL._pr_prices(lo, hi).assign(source="pr_zip"))
    if len(b):
        b["date"] = pd.to_datetime(b["date"]).dt.normalize()
        b["_r"] = b["series"].map(CL.SER_RANK)
        b = b.sort_values(["date", "symbol", "_r"]).drop_duplicates(["date", "symbol"])
        m = a.merge(b, on=["date", "symbol"], suffixes=("_bc", "_pr"))
        res["pr_vs_bhavcopy_2019H1"] = {
            "matched_rows": int(len(m)),
            **{k: {"bhavcopy": int(m[k + "_bc"].sum()), "pr_zip": int(m[k + "_pr"].sum()),
                   "both": int((m[k + "_bc"] & m[k + "_pr"]).sum())} for k in ("l_full", "u_full", "l_open", "u_open")}}
    else:
        res["pr_vs_bhavcopy_2019H1"] = "PR zips not found (set NQ_PR_DIR)"
    return res


# ------------------------------------------------------------------------------------------------ helpers
def next_unlocked(dates: pd.DatetimeIndex, d, t: str, LK: CL.Locks, kind="l_full", strict=False):
    """First session after d (in the ticker's own calendar) that is not locked (strict: also not on NSE's L list)."""
    k = dates.searchsorted(pd.Timestamp(d), side="right")
    for j in range(k, len(dates)):
        dj = dates[j]
        if LK.has(kind, t, dj) or (strict and LK.has("bh_low", t, dj)):
            continue
        return j
    return None


# ------------------------------------------------------------------------------------------------ part: S-file
def part_swing_file(LK: CL.Locks) -> dict:
    from run_bhanushali_path1 import corrected_universe
    f = pd.read_csv(ROOT / "research" / "substrate" / "tv_review" / "all_trades_uncapped.csv",
                    parse_dates=["entry_date", "exit_date"])
    f = f[(f["entry_date"] >= LO) & (f["entry_date"] <= HI)].copy()          # sealed rule FIRST
    f["tkr"] = f["tv_symbol"].str.replace("NSE:", "", regex=False)
    res = {"anchor": {"rows_in_window": int(len(f)), "sum_R": round(float(f["R"].sum()), 2),
                      "open_at_export_eos": int((f["reason"] == "eos").sum())}}
    print("S-file anchor", res["anchor"], flush=True)
    for k in ("l_full", "l_open"):
        f[k + "_exit"] = [LK.has(k, t, d) for t, d in zip(f["tkr"], f["exit_date"])]
    for k in ("u_full", "u_open"):
        f[k + "_entry"] = [LK.has(k, t, d) for t, d in zip(f["tkr"], f["entry_date"])]
    stop = f["reason"].astype(str).str.startswith("stop")
    res["counts"] = {
        "stop_exits": int(stop.sum()),
        "stop_exits_on_l_full": int((stop & f["l_full_exit"]).sum()),
        "stop_exits_on_l_open": int((stop & f["l_open_exit"]).sum()),
        "all_exits_on_l_full": int(f["l_full_exit"].sum()), "all_exits_on_l_open": int(f["l_open_exit"].sum()),
        "exit_reasons_on_l_full": f.loc[f["l_full_exit"], "reason"].value_counts().to_dict(),
        "entries": int(len(f)), "entries_on_u_full": int(f["u_full_entry"].sum()),
        "entries_on_u_open": int(f["u_open_entry"].sum())}
    # analytic re-price of exits on a lower-locked session (METHOD §4), adjusted opens of the corrected universe
    ou = corrected_universe()
    rows = []
    for kind, strict in (("l_full", False), ("l_full", True), ("l_open", False)):
        flag = f[kind + "_exit"] & (f["reason"] != "eos")
        dR = 0.0
        for r in f[flag].itertuples():
            df = ou[r.tkr]
            idx = pd.DatetimeIndex(df.index).normalize()
            j = next_unlocked(idx, r.exit_date, r.tkr, LK, kind, strict)
            w = 0.5 if str(r.reason).endswith("_half") else 1.0
            risk = float(r.entry) - float(r.stop)
            new = float(df["Open"].iloc[j]) if j is not None else float(df["Close"].iloc[-1])
            d = w * (new - float(r.exit_px)) / risk if risk > 0 else 0.0
            dR += d
            if kind == "l_full" and not strict:
                rows.append({"ticker": r.tkr, "entry_date": r.entry_date.date(), "exit_date": r.exit_date.date(),
                             "reason": r.reason, "R": r.R, "exit_px": r.exit_px,
                             "new_exit_date": idx[j].date() if j is not None else None, "new_px": round(new, 2),
                             "dR": round(d, 3)})
        res[f"analytic_dR_{kind}{'_strict' if strict else ''}"] = {"n": int(flag.sum()), "sum_dR": round(dR, 3)}
    pd.DataFrame(rows).to_csv(OUT / "s_file_locked_exits.csv", index=False)
    f.loc[f["u_full_entry"] | f["u_open_entry"], ["tkr", "entry_date", "entry", "R", "reason", "u_full_entry",
                                                  "u_open_entry"]].to_csv(OUT / "s_file_locked_entries.csv",
                                                                          index=False)
    return res


# ------------------------------------------------------------------------------------------------ part: live
def part_live(LK: CL.Locks, t: pd.DataFrame) -> dict:
    ic = json.loads((ROOT / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    rows = pd.DataFrame(ic["rows"])
    pt = pd.read_json(ROOT / "results" / "paper_trades_10l.jsonl", lines=True)
    bar = t.set_index(["tkr", "date"])
    res = {"issued_calls_as_of": ic.get("as_of"), "issued_rows": int(len(rows)), "paper_10l_rows": int(len(pt))}
    ex = []

    def chk(src, tk, d, side):
        if d is None or (isinstance(d, float) and np.isnan(d)) or pd.isna(d):
            return None
        d = pd.Timestamp(d).normalize()
        flags = {k: LK.has(k, tk, d) for k in (("u_full", "u_open") if side == "entry" else ("l_full", "l_open"))}
        if any(flags.values()):
            b = bar.loc[(tk, d)] if (tk, d) in bar.index else None
            ex.append({"source": src, "ticker": tk, "side": side, "date": str(d.date()), **flags,
                       **({k: float(b[k]) for k in ("prev_close", "open", "high", "low", "close")} if b is not None
                          else {})})
        return flags

    for src, df, ed, xd in (("issued_calls", rows, "entry_date", "exit_date"),
                            ("paper_10l", pt, "entry_date", "exit_date")):
        fl = df[df[ed].notna()]
        n_ent = len(fl)
        n_exit = int(fl[xd].notna().sum())
        ce = [chk(src, r[0], r[1], "entry") for r in zip(fl["ticker"], fl[ed])]
        cx = [chk(src, r[0], r[1], "exit") for r in zip(fl["ticker"], fl[xd])]
        res[src] = {"fills": int(n_ent), "exits": n_exit,
                    "entries_on_u_full": sum(1 for c in ce if c and c["u_full"]),
                    "entries_on_u_open": sum(1 for c in ce if c and c["u_open"]),
                    "exits_on_l_full": sum(1 for c in cx if c and c["l_full"]),
                    "exits_on_l_open": sum(1 for c in cx if c and c["l_open"]),
                    "stop_exits": (int(fl["exit_reason"].astype(str).str.startswith("stop").sum())
                                   if "exit_reason" in fl.columns else None)}
        if src == "issued_calls":
            nf = df[df[ed].isna()]
            res[src]["not_filled_rows"] = int(len(nf))
            res[src]["not_filled_reasons"] = nf["not_filled_reason"].astype(str).value_counts().to_dict()
            # any lock in the buy window of an unfilled call (the per-session refusal would have kept it live)
            lk = 0
            for r in nf.itertuples():
                if not isinstance(r.buy_window_start, str):
                    continue
                for d in pd.bdate_range(r.buy_window_start, r.buy_window_end):
                    if LK.has("u_full", r.ticker, d) or LK.has("u_open", r.ticker, d):
                        lk += 1
                        ex.append({"source": src, "ticker": r.ticker, "side": "unfilled_window", "date": str(d.date()),
                                   "u_full": LK.has("u_full", r.ticker, d), "u_open": LK.has("u_open", r.ticker, d)})
            res[src]["unfilled_window_sessions_locked_up"] = lk
    res["examples"] = ex
    return res


# ------------------------------------------------------------------------------------------------ part: swing engine
def patched_r94(R94):
    """In-memory copy of the engine with ONE insertion: a queued sell does not fill on a blocked session."""
    src = Path(R94.__file__).read_text(encoding="utf-8")
    a = '                act, rs = p["pending"]\n                px = s["o"][i]\n'
    assert src.count(a) == 1, "anchor text for the exit patch not unique"
    src = src.replace(a, '                act, rs = p["pending"]\n'
                         '                if _LOCK_EXIT is not None and _LOCK_EXIT(t, d, act, rs):\n'
                         '                    continue\n'
                         '                px = s["o"][i]\n')
    mod = types.ModuleType("run_bhanushali_weekly_rank_lockpatch")
    mod.__file__ = R94.__file__
    sys.modules[mod.__name__] = mod
    exec(compile(src, "run_bhanushali_weekly_rank_lockpatch", "exec"), mod.__dict__)
    mod._LOCK_EXIT = None
    return mod


class ExitBlock:
    def __init__(self, LK, kind="l_full", strict=False, active=True):
        self.LK, self.kind, self.strict, self.active = LK, kind, strict, active
        self.deferred: dict = {}
        self.log: list = []

    def __call__(self, t, d, act, rs):
        d = pd.Timestamp(d).normalize()
        locked = self.LK.has(self.kind, t, d)
        blocked = locked or (self.strict and t in self.deferred and self.LK.has("bh_low", t, d))
        if not self.active:
            if locked:
                self.log.append({"tkr": t, "date": str(d.date()), "act": act, "reason": rs, "blocked": False})
            return False
        if blocked:
            self.deferred.setdefault(t, d)
            self.log.append({"tkr": t, "date": str(d.date()), "act": act, "reason": rs, "blocked": True,
                             "friday": d.weekday() == 4})
            return True
        self.deferred.pop(t, None)
        return False


class EntryBlock:
    """pretrade_refusal-compatible hook: refuse a fill on an upper-locked session (the order stays live)."""

    def __init__(self, LK, kind="u_full", active=True):
        self.LK, self.kind, self.active = LK, kind, active
        self.log: list = []

    def reason(self, t, d, s=None, i=None):
        d = pd.Timestamp(d).normalize()
        if self.LK.has(self.kind, t, d):
            self.log.append({"tkr": t, "date": str(d.date())})
            return "upper lock" if self.active else None
        return None


def nav_metrics(out) -> dict:
    nav = pd.Series(out["curve"], dtype=float)
    nav.index = pd.DatetimeIndex(nav.index).normalize()
    nav = nav[~nav.index.duplicated(keep="last")].sort_index()
    nav = nav[(nav.index >= LO) & (nav.index <= HI)]
    r = nav.pct_change().dropna()
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    return {"cagr_pct": float(((nav.iloc[-1] / nav.iloc[0]) ** (1 / yrs) - 1) * 100),
            "sharpe": float(r.mean() / r.std() * np.sqrt(252)), "maxdd_pct": float((nav / nav.cummax() - 1).min() * 100),
            "nav_first": str(nav.index[0].date()), "nav_last": str(nav.index[-1].date())}


def ledger_metrics(led: list) -> dict:
    d = pd.DataFrame(led)
    d["entry_date"] = pd.to_datetime(d["entry_date"])
    w = d[(d["entry_date"] >= LO) & (d["entry_date"] <= HI)]
    return {"trades_all": int(len(d)), "trades_window": int(len(w)), "sum_R_window": float(w["R"].astype(float).sum()),
            "open_at_cut_window": int((w["reason"] == "eos").sum()),
            "stop_exits_window": int(w["reason"].astype(str).str.startswith("stop").sum())}


def swing_arm(R94p, ctx, kw, a_grade, LK, arm: str):
    ex_kind = {"base": None, "cf_exit": "l_full", "cf_entry": None, "cf_both": "l_full", "cf_both_open": "l_open",
               "cf_both_strict": "l_full", "inert": "never"}[arm]
    en_kind = {"base": None, "cf_exit": None, "cf_entry": "u_full", "cf_both": "u_full", "cf_both_open": "u_open",
               "cf_both_strict": "u_full", "inert": None}[arm]
    if arm == "base":                                   # log-only hooks: count what the live engine does today
        xb, eb = ExitBlock(LK, "l_full", active=False), EntryBlock(LK, "u_full", active=False)
    elif arm == "inert":
        xb, eb = (lambda *a: False), None
    else:
        xb = ExitBlock(LK, ex_kind, strict=(arm == "cf_both_strict")) if ex_kind else None
        eb = EntryBlock(LK, en_kind) if en_kind else None
    R94p._LOCK_EXIT = xb
    led: list = []
    out = R94p.backtest(ctx.P, ctx.mem, ledger=led, a_grade=a_grade, demerger_events=ctx.events,
                        pretrade_refusal=eb, **kw)
    R94p._LOCK_EXIT = None
    res = {**ledger_metrics(led), "nav": nav_metrics(out), "engine_trades": out["trades"]}
    if isinstance(xb, ExitBlock):
        res["exit_hook_log"] = xb.log
    if isinstance(eb, EntryBlock):
        res["entry_hook_log"] = eb.log
    return res, led


def part_swing(LK: CL.Locks) -> dict:
    from nq.lab import ensemble as E
    from nq.lab import runs as L
    t0 = time.time()
    ctx = E.prepare_context()
    R94 = L._engine()[0]
    R94p = patched_r94(R94)
    ag = ctx.a_grade("default")
    res = {"cut": L.CUT, "last_bar": str(ctx.last_bar.date())}

    def kw_of(cfg, start):
        k = L.engine_kwargs({**L.normalize_config({}), **cfg})
        k["start"] = start
        return k

    books = {
        "s_unc": kw_of({"uncapped": True}, "2017-01-01"),
        "s_cap": kw_of({}, "2019-01-01"),
    }
    # anchors (rule 4)
    k = kw_of({"uncapped": True, "fill_guard": None}, "2017-01-01")
    led: list = []
    R94.backtest(ctx.P, ctx.mem, ledger=led, a_grade=ag, demerger_events=ctx.events, **k)
    k2 = books["s_cap"]
    led2: list = []
    out2 = R94.backtest(ctx.P, ctx.mem, ledger=led2, a_grade=ag, demerger_events=ctx.events, **k2)
    nav = pd.Series(out2["curve"], dtype=float)
    nav.index = pd.DatetimeIndex(nav.index).normalize()
    nav = nav[~nav.index.duplicated(keep="last")].sort_index()
    cg = ((nav.iloc[-1] / nav.iloc[0]) ** (365.25 / (nav.index[-1] - nav.index[0]).days) - 1) * 100
    res["anchors"] = {"s_unc_pre_guard_trades": len(led), "s_unc_expected": ANCHOR_UNC_TRADES,
                      "s_cap_trades": len(led2), "s_cap_pre_tax_cagr_pct": round(float(cg), 2),
                      "s_cap_expected": ANCHOR_CAP}
    res["anchors"]["ok"] = (len(led) == ANCHOR_UNC_TRADES and len(led2) == ANCHOR_CAP[0]
                            and abs(cg - ANCHOR_CAP[1]) <= 0.01)
    print("swing anchors", res["anchors"], round(time.time() - t0), flush=True)
    if not res["anchors"]["ok"]:
        return res

    # S-file-sim diagnostic: the committed file's config on the lab context (P2 exit, no guard, no staleness)
    import run_bhanushali_cron as CRON
    kf = dict(**CRON.LIVE_DISCIPLINE, **CRON.P2_EXIT, start="2017-01-01", uncapped=True)
    f = pd.read_csv(ROOT / "research" / "substrate" / "tv_review" / "all_trades_uncapped.csv",
                    parse_dates=["entry_date", "exit_date"])
    f = f[(f["entry_date"] >= LO) & (f["entry_date"] <= HI) & (f["exit_date"] <= HI) & (f["reason"] != "eos")]
    f["tkr"] = f["tv_symbol"].str.replace("NSE:", "", regex=False)
    ledf: list = []
    R94.backtest(ctx.P, ctx.mem, ledger=ledf, a_grade=ag, demerger_events=ctx.events, **kf)
    s = pd.DataFrame(ledf)
    s["entry_date"] = pd.to_datetime(s["entry_date"]).dt.normalize()
    m = f.merge(s[["tkr", "entry_date", "R"]], on=["tkr", "entry_date"], how="left", suffixes=("", "_sim"))
    match = float(((m["R_sim"] - m["R"]).abs() <= 0.01).mean())
    res["s_file_sim_match"] = {"file_rows_closed_by_cut": int(len(f)), "matched_key": int(m["R_sim"].notna().sum()),
                               "matched_R_0.01": int(((m["R_sim"] - m["R"]).abs() <= 0.01).sum()),
                               "share": round(match, 4)}
    if match >= 0.95:
        books["s_file_sim"] = kf
    print("s_file_sim match", res["s_file_sim_match"], flush=True)

    arms = ("inert", "base", "cf_exit", "cf_entry", "cf_both", "cf_both_open", "cf_both_strict")
    for b, kw in books.items():
        res[b] = {}
        for arm in arms:
            r, led = swing_arm(R94p, ctx, kw, ag, LK, arm)
            res[b][arm] = r
            if arm in ("base", "cf_both"):
                pd.DataFrame(led)[["tkr", "entry_date", "exit_date", "entry", "stop0", "exit_px", "R", "reason"]].to_csv(
                    OUT / f"ledger_{b}_{arm}.csv", index=False)
            print(b, arm, {k: v for k, v in r.items() if not k.endswith("_log")}, round(time.time() - t0), flush=True)
        base = res[b]["base"]
        res[b]["inert_ok"] = (res[b]["inert"]["sum_R_window"] == base["sum_R_window"]
                              and res[b]["inert"]["nav"] == base["nav"])
        # base counts on locked sessions, entries 2019-01..2024-06 (from the base ledger + the log-only hooks)
        bl = pd.read_csv(OUT / f"ledger_{b}_base.csv", parse_dates=["entry_date", "exit_date"])
        bl = bl[(bl["entry_date"] >= LO) & (bl["entry_date"] <= HI)]
        st = bl["reason"].astype(str).str.startswith("stop")
        for k in ("l_full", "l_open"):
            bl[k] = [LK.has(k, t_, d) for t_, d in zip(bl["tkr"], bl["exit_date"])]
        for k in ("u_full", "u_open"):
            bl[k] = [LK.has(k, t_, d) for t_, d in zip(bl["tkr"], bl["entry_date"])]
        res[b]["counts_window"] = {
            "trades": int(len(bl)), "stop_exits": int(st.sum()),
            "stop_exits_on_l_full": int((st & bl["l_full"] & (bl["reason"] != "eos")).sum()),
            "stop_exits_on_l_open": int((st & bl["l_open"] & (bl["reason"] != "eos")).sum()),
            "all_exits_on_l_full": int((bl["l_full"] & (bl["reason"] != "eos")).sum()),
            "all_exits_on_l_open": int((bl["l_open"] & (bl["reason"] != "eos")).sum()),
            "entries_on_u_full": int(bl["u_full"].sum()), "entries_on_u_open": int(bl["u_open"].sum()),
            "queued_sells_on_l_full_any_entry_date": len(base.get("exit_hook_log", [])),
            "fill_attempts_on_u_full_any_entry_date": len(base.get("entry_hook_log", []))}
        bl[bl[["l_full", "l_open", "u_full", "u_open"]].any(axis=1)].to_csv(OUT / f"locked_trades_{b}_base.csv",
                                                                          index=False)
        for arm in arms[2:]:
            r = res[b][arm]
            r["delta_vs_base"] = {"sum_R_window": r["sum_R_window"] - base["sum_R_window"],
                                  "trades_window": r["trades_window"] - base["trades_window"],
                                  "cagr_pp": r["nav"]["cagr_pct"] - base["nav"]["cagr_pct"],
                                  "sharpe": r["nav"]["sharpe"] - base["nav"]["sharpe"],
                                  "maxdd_pp": r["nav"]["maxdd_pct"] - base["nav"]["maxdd_pct"]}
            r["n_exit_blocks"] = len(r.get("exit_hook_log", []))
            r["n_exit_blocks_friday"] = sum(1 for x in r.get("exit_hook_log", []) if x.get("friday"))
            r["n_entry_refusals"] = len(r.get("entry_hook_log", []))
    res["seconds"] = round(time.time() - t0)
    return res


# ------------------------------------------------------------------------------------------------ part: 0001
def patched_rb():
    from nq.engine import rebalance_book as RB
    src = Path(RB.__file__).read_text(encoding="utf-8")
    a = "                plans.append((tkr, px, adv, delta, exiting))\n"
    assert src.count(a) == 1
    src = src.replace(a, "                if _LOCK is not None and _LOCK(tkr, t, delta):\n"
                         "                    continue\n" + a)
    mod = types.ModuleType("nq.engine.rebalance_book_lockpatch")
    mod.__package__ = "nq.engine"
    mod.__file__ = RB.__file__
    sys.modules[mod.__name__] = mod
    exec(compile(src, "rebalance_book_lockpatch", "exec"), mod.__dict__)
    mod._LOCK = None
    return mod


class RBLock:
    def __init__(self, LK, sell_kind=None, buy_kind=None, log_only=False):
        self.LK, self.sk, self.bk, self.log_only = LK, sell_kind, buy_kind, log_only
        self.log: list = []

    def __call__(self, tkr, t, delta):
        d = pd.Timestamp(t).normalize()
        kind = self.sk if delta < 0 else self.bk
        if kind and self.LK.has(kind, tkr, d):
            self.log.append({"tkr": tkr, "date": str(d.date()), "side": "sell" if delta < 0 else "buy"})
            return not self.log_only
        return False


def part_0001(LK: CL.Locks) -> dict:
    import run_0001_xsec_momentum as M
    from nq.data.membership import load_membership
    from nq.engine.rebalance_book import RebalanceConfig
    from nq.universe import build_universe
    from run_bhanushali_path1 import corrected_universe
    t0 = time.time()
    ohlcv, mem = corrected_universe(), load_membership()
    p = M.add_signals(build_universe(ohlcv, mem, start=M.START, end=M.END))
    keep = p["ticker"].isin(p.loc[p["size_band"] == M.BAND, "ticker"].unique())
    band = p[keep].copy()
    band["rank"] = np.where(band["eligible"] & (band["size_band"] == M.BAND) & band["nms"].notna(), band["nms"], np.nan)
    RBp = patched_rb()
    cfg = RebalanceConfig(**M.BOOK)
    res = {"window": [M.START, M.END]}

    def run(hook):
        RBp._LOCK = hook
        bt = RBp.simulate_rebalance_book(band, cfg=cfg, start=M.START, end=M.END, initial_capital=1_000_000.0)
        RBp._LOCK = None
        m = bt["metrics"]
        return {"cagr_pct": m["cagr_pct"], "sharpe": m["sharpe"], "maxdd_pct": m["max_drawdown_pct"],
                "n_trades": m["n_trades"]}, bt

    base_hook = RBp_log = RBLock(LK, "l_full", "u_full", log_only=True)
    base, bt = run(base_hook)
    res["anchor"] = {"cagr_pct": base["cagr_pct"], "sharpe": base["sharpe"], "expected": ANCHOR_0001,
                     "ok": base["cagr_pct"] == ANCHOR_0001[0] and abs(base["sharpe"] - ANCHOR_0001[1]) < 5e-4}
    print("0001 anchor", res["anchor"], round(time.time() - t0), flush=True)
    if not res["anchor"]["ok"]:
        return res
    res["base"] = base
    lg = pd.DataFrame(RBp_log.log)
    open_hook = RBLock(LK, "l_open", "u_open", log_only=True)
    run(open_hook)
    lo_ = pd.DataFrame(open_hook.log)
    tr = pd.DataFrame(bt["trades"])
    tr["l_full"] = [LK.has("l_full", a, b) for a, b in zip(tr["ticker"], pd.to_datetime(tr["exit_date"]))]
    tr["l_open"] = [LK.has("l_open", a, b) for a, b in zip(tr["ticker"], pd.to_datetime(tr["exit_date"]))]
    tr["year"] = pd.to_datetime(tr["exit_date"]).dt.year
    res["counts"] = {
        "sell_rows": int(len(tr)), "sell_rows_on_l_full": int(tr["l_full"].sum()),
        "sell_rows_on_l_open": int(tr["l_open"].sum()),
        "sell_rows_on_l_full_2017_18": int((tr["l_full"] & (tr["year"] <= 2018)).sum()),
        "planned_buys_on_u_full": int((lg["side"] == "buy").sum()) if len(lg) else 0,
        "planned_sells_on_l_full": int((lg["side"] == "sell").sum()) if len(lg) else 0,
        "planned_buys_on_u_open": int((lo_["side"] == "buy").sum()) if len(lo_) else 0,
        "planned_sells_on_l_open": int((lo_["side"] == "sell").sum()) if len(lo_) else 0,
        "planned_buys_on_u_full_distinct_names": int(lg.loc[lg["side"] == "buy", "tkr"].nunique()) if len(lg) else 0}
    tr[tr["l_full"] | tr["l_open"]].to_csv(OUT / "o0001_locked_sells.csv", index=False)
    if len(lg):
        lg.to_csv(OUT / "o0001_locked_planned_trades_full.csv", index=False)
    inert, _ = run(lambda *a: False)
    res["inert_ok"] = inert == base
    for arm, hook in (("cf_sell", RBLock(LK, "l_full", None)), ("cf_buy", RBLock(LK, None, "u_full")),
                      ("cf_both", RBLock(LK, "l_full", "u_full")), ("cf_both_open", RBLock(LK, "l_open", "u_open"))):
        r, _ = run(hook)
        r["n_blocked_trade_sessions"] = len(hook.log)
        r["delta_vs_base"] = {"cagr_pp": round(r["cagr_pct"] - base["cagr_pct"], 3),
                              "sharpe": round(r["sharpe"] - base["sharpe"], 4),
                              "maxdd_pp": round(r["maxdd_pct"] - base["maxdd_pct"], 3)}
        res[arm] = r
        print("0001", arm, r, round(time.time() - t0), flush=True)
    res["seconds"] = round(time.time() - t0)
    return res


def main() -> int:
    parts = sys.argv[1:] or ["locks", "swing_file", "live", "swing", "0001"]
    OUT.mkdir(parents=True, exist_ok=True)
    t, LK = load_locks()
    print("lock table", len(t), flush=True)
    if "locks" in parts:
        dump("locks.json", part_locks(t))
    if "swing_file" in parts:
        dump("swing_file.json", part_swing_file(LK))
    if "live" in parts:
        dump("live_record.json", part_live(LK, t))
    if "swing" in parts:
        r = part_swing(LK)
        for b in ("s_unc", "s_cap", "s_file_sim"):
            for arm, v in (r.get(b) or {}).items():
                if isinstance(v, dict):
                    for k in ("exit_hook_log", "entry_hook_log"):
                        if k in v:
                            pd.DataFrame(v.pop(k)).to_csv(OUT / f"hooklog_{b}_{arm}_{k[:-4]}.csv", index=False)
        dump("swing_engine.json", r)
    if "0001" in parts:
        dump("o0001.json", part_0001(LK))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
