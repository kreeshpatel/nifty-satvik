"""MEASUREMENT: historical replay of the corporate-action engine against the exchange's own announcement record.

Method (fixed before results):
- Prices: nq.data.bhavcopy store (data/bhavcopy.parquet), series EQ/BE/BZ, 2019-01-01..2026-11-27.
- Truth: diagnostics/research/foundation_audit_2026Q3/corpactions_raw.parquet (the NSE corporate-actions harvest,
  ex-dates 2019-01-01..2026-06-24). BONUS and SPLIT rows parsed by ca_engine.parse_announcement. The replay window
  is therefore 2019-01-01..2026-06-24; later events have no harvested truth.
- Observable truth event: the symbol has a bhavcopy row on the ex-date AND on its previous session (otherwise f
  cannot be computed; listed separately as unobservable).
- Two readings:
  (1) FULL: announcements (b) = the truth file itself, reachable. Measures AUTO_APPLY: recall = observable
      BONUS/SPLIT events classified AUTO_APPLY with the right factor (within 0.5%) on the right date; false
      AUTO_APPLY = AUTO_APPLY on a (symbol, date) with no BONUS/SPLIT announcement, or with the wrong factor.
      Because (b) is the truth file, AUTO_APPLY precision against it is close to tautological: the informative
      part is recall (does the exchange factor agree with the announcement) and the HOLD list (disagreements).
  (2) EXCHANGE-ONLY: no announcements, reachable = False (the PROVISIONAL path). Measures what (a) alone does:
      recall = observable events classified PROVISIONAL with the right factor and date; false positives =
      PROVISIONAL BONUS/SPLIT on a (symbol, date) with no BONUS/SPLIT announcement within +-3 sessions,
      broken down by what the announcement record says happened that day (dividend, demerger, rights, none).
- Dependence: events are counted once per (symbol, ex-date); nothing is resampled.

    python pipelines/diagnostics/ca_engine_replay.py [--from 2019-01-01 --to 2026-06-24] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nq.data import bhavcopy as BC  # noqa: E402
from nq.data import ca_engine as E  # noqa: E402

TRUTH = ROOT / "diagnostics" / "research" / "foundation_audit_2026Q3" / "corpactions_raw.parquet"
OUT = ROOT / "diagnostics" / "research" / "explore" / "2026-11-29_ca_engine_replay.json"
DUMP = None


def truth_frame(lo, hi) -> pd.DataFrame:
    c = pd.read_parquet(TRUTH)
    rows = [{"symbol": str(r.symbol).strip(), "exDate": r.exDate, "subject": r.subject} for r in c.itertuples(index=False)]
    a = E.announcements_frame(rows, E.load_symbol_changes())   # current -> point-in-time tickers (HEG/HEGAM)
    return a[(a["ex_date"] >= pd.Timestamp(lo)) & (a["ex_date"] <= pd.Timestamp(hi))].drop_duplicates(["symbol", "ex_date", "subject"])


def run(lo: str, hi: str) -> dict:
    bhav = BC.load()
    bhav = bhav[(bhav["date"] >= pd.Timestamp(lo) - pd.Timedelta(days=10)) & (bhav["date"] <= pd.Timestamp(hi))]
    ann = truth_frame(lo, hi)
    ef = E.exchange_factors(bhav)
    efk = set(zip(ef["symbol"], ef["date"]))
    # Truth is scored per (symbol, ex-date): a bonus and a split on the same day are ONE event whose factor is the
    # product (the engine applies the combined factor; scoring each half separately would count it twice as a miss).
    comb = E._keyed(ann, set(ann["symbol"]))
    bs = pd.DataFrame([v for v in comb.values() if v["kind"] in ("BONUS", "SPLIT")])
    if len(bs):
        bs["ex_date"] = pd.to_datetime(bs["ex_date"])
    obs = bs[[(s, d) in efk for s, d in zip(bs["symbol"], bs["ex_date"])]]
    unobs = bs[[(s, d) not in efk for s, d in zip(bs["symbol"], bs["ex_date"])]]
    names = sorted(set(bhav["symbol"]))
    out = {"window": [lo, hi], "bhavcopy_days": int(bhav["date"].nunique()), "truth_bonus_split": int(len(bs)),
           "observable": int(len(obs)), "unobservable": int(len(unobs)),
           "unobservable_list": [f"{r.symbol} {r.ex_date.date()} {r.subject}" for r in unobs.itertuples()][:200]}
    truth_key = {(r.symbol, r.ex_date): r for r in bs.itertuples(index=False)}
    ann_any = {(r.symbol, r.ex_date): r.kind for r in ann.itertuples(index=False)}

    # (1) FULL
    full = E.decide(names, bhav, ann, ann_reachable=True, since=lo, provisional=False)
    if DUMP:
        pd.DataFrame([{"symbol": d.symbol, "date": d.date, "classification": d.classification, "rule": d.rule,
                       "factor": "" if d.factor is None or d.rule == "DIVIDEND" else f"{d.factor:.6f}"} for d in full
                      if d.rule in ("AUTO_APPLY", "HOLD", "DIVIDEND", "PENDING")]).sort_values(["date", "symbol"]).to_csv(DUMP, index=False)
    auto = [d for d in full if d.rule == "AUTO_APPLY"]
    auto_k = {(d.symbol, pd.Timestamp(d.date)): d for d in auto}
    hits, misses = [], []
    for r in obs.itertuples(index=False):
        d = auto_k.get((r.symbol, r.ex_date))
        (hits if d and abs(d.factor / r.factor - 1) <= E.AGREE_TOL else misses).append(r)
    false_auto = [d for k, d in auto_k.items() if k not in truth_key or abs(d.factor / truth_key[k].factor - 1) > E.AGREE_TOL]
    miss_detail = []
    fk = ef.set_index(["symbol", "date"])["f"]
    for r in misses:
        f = fk.get((r.symbol, r.ex_date))
        dec = next((d for d in full if d.symbol == r.symbol and pd.Timestamp(d.date) == r.ex_date), None)
        miss_detail.append({"symbol": r.symbol, "ex_date": str(r.ex_date.date()), "subject": r.subject,
                            "announced_factor": round(r.factor, 6), "exchange_f": None if f is None else round(float(f), 6),
                            "engine": None if dec is None else f"{dec.classification}/{dec.rule}"})
    out["full"] = {"auto_apply": len(auto), "recall_hits": len(hits), "recall_misses": len(misses),
                   "recall_pct": round(100 * len(hits) / max(len(obs), 1), 3), "false_auto_apply": len(false_auto),
                   "false_auto_apply_list": [f"{d.symbol} {d.date} f={d.factor:.4f}" for d in false_auto],
                   "misses": miss_detail,
                   "rules": pd.Series([d.rule for d in full]).value_counts().to_dict(),
                   "hold_classes": pd.Series([d.classification for d in full if d.rule == "HOLD"]).value_counts().to_dict()}

    # (2) EXCHANGE-ONLY
    ex = E.decide(names, bhav, None, ann_reachable=False, since=lo, provisional=True)
    prov = [d for d in ex if d.rule == "PROVISIONAL"]
    pk = {(d.symbol, pd.Timestamp(d.date)): d for d in prov}
    ph = [r for r in obs.itertuples(index=False) if (d := pk.get((r.symbol, r.ex_date))) and abs(d.factor / r.factor - 1) <= E.AGREE_TOL]
    std_obs = [r for r in obs.itertuples(index=False) if E.match_standard(r.factor, 1e-6)]
    sessions = sorted(set(bhav["date"]))
    pos = {d: i for i, d in enumerate(sessions)}

    def near_truth(sym, day):
        i = pos.get(day)
        if i is None:
            return False
        return any((sym, sessions[j]) in truth_key for j in range(max(0, i - 3), min(len(sessions), i + 4)))
    fp = [d for k, d in pk.items() if not near_truth(*k)]
    out["exchange_only"] = {"provisional": len(prov), "recall_hits_all": len(ph),
                            "recall_pct_all": round(100 * len(ph) / max(len(obs), 1), 3),
                            "standard_ratio_events": len(std_obs),
                            "recall_pct_standard": round(100 * sum(1 for r in std_obs if (d := pk.get((r.symbol, r.ex_date))) and abs(d.factor / r.factor - 1) <= E.AGREE_TOL) / max(len(std_obs), 1), 3),
                            "false_positive_provisional": len(fp),
                            "false_positive_by_announced_kind": pd.Series([ann_any.get((d.symbol, pd.Timestamp(d.date)), "none") for d in fp]).value_counts().to_dict(),
                            "false_positive_list": [f"{d.symbol} {d.date} {d.classification} {d.ratio} f={d.factor:.4f}" for d in fp][:200],
                            "rules": pd.Series([d.rule for d in ex]).value_counts().to_dict()}
    # (3) GENUINE_MOVE back-test (owner rule 2026-11-29; ADDED after the first look at the replay)
    # Historical holds = the live engine's trigger: a session whose open or close is >= 15% below the previous
    # close (run_bhanushali_weekly_rank.CA_HOLD_DROP). The rule releases a hold when the vendor moved > 15%, the
    # vendor and exchange closes agree within 1%, and no share-count-changing event is announced within 10
    # sessions. ASSUMPTION: no point-in-time vendor history exists for 2019-26 (today's vendor series is
    # back-adjusted), so the vendor close is taken as the exchange close; the agreement test then always passes
    # and the back-test measures the announcement leg. "Turned out to be a real corporate action" is checked
    # against two INDEPENDENT lists: a share-count event in the truth file within +-30 sessions (3x the rule's
    # window), and the repo's demerger register.
    sessions_by_sym = {sym: list(g["date"]) for sym, g in ef.groupby("symbol")}
    share = {}
    for r in ann[ann["kind"].isin(E.SHARE_COUNT_KINDS)].itertuples(index=False):
        share.setdefault(r.symbol, set()).add(pd.Timestamp(r.ex_date))
    reg = pd.read_csv(ROOT / "data" / "corporate_actions_demerger_register.csv", comment="#")
    reg_k = {(str(a).strip(), pd.Timestamp(b)) for a, b in zip(reg["ticker"], reg["ex_date"])}

    def near(sym, day, n):
        ds = share.get(sym)
        if not ds:
            return False
        sess = sessions_by_sym.get(sym) or []
        i = sess.index(day)
        lo_, hi_ = sess[max(0, i - n)], sess[min(len(sess) - 1, i + n)]
        return any(lo_ <= x <= hi_ for x in ds)

    drops = ef[(ef["date"] >= pd.Timestamp(lo)) & ((ef[["open", "close"]].min(axis=1) / ef["last_close"]) <= 1 - 0.15)]
    released, kept, real = [], [], []
    for r in drops.itertuples(index=False):
        d = pd.Timestamp(r.date)
        if abs(r.close / r.last_close - 1) > E.MOVE_FLAG and not near(r.symbol, d, E.SHARE_EVENT_SESSIONS):
            released.append(r)
            sess = sessions_by_sym[r.symbol]
            i = sess.index(d)
            window = set(sess[max(0, i - 30): i + 31])
            if near(r.symbol, d, 30) or any((r.symbol, x) in reg_k for x in window):
                real.append(f"{r.symbol} {d.date()} close {r.close / r.last_close - 1:+.1%}")
        else:
            kept.append(r)
    out["genuine_move"] = {"historical_hold_days": int(len(drops)), "released": len(released), "kept_held": len(kept),
                           "released_that_were_real_corporate_actions": len(real), "real_list": real[:100],
                           "kept_reason": "open-only drop (close within 15%) or a share-count event within 10 sessions"}

    # (4) the hold list after the hold filter (FULL reading)
    holds = [d for d in full if d.rule == "HOLD"]
    out["hold_list"] = {"n": len(holds), "by_classification": pd.Series([d.classification for d in holds]).value_counts().to_dict(),
                        "by_year": pd.Series([d.date[:4] for d in holds]).value_counts().sort_index().to_dict(),
                        "sample": [f"{d.symbol} {d.date} {d.classification}: {(d.sources or {}).get('announcement')}" for d in holds][:40]}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="lo", default="2019-01-01")
    ap.add_argument("--to", dest="hi", default="2026-06-24")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--dump-csv", default=None)
    a = ap.parse_args()
    DUMP = a.dump_csv
    res = run(a.lo, a.hi)
    Path(a.out).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if not k.endswith("_list")}, indent=1, default=str)[:4000])
