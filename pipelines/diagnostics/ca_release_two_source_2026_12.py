"""MEASUREMENT (owner item F, 2026-12-04): the two-source corporate-action hold release (nq/data/ca_release.py)
against every historical hold and every known corporate action. Pass mark, pre-stated by the owner: 0 wrong releases.

Method (fixed before results):
- Candidates: GM.hold_candidates on EXCHANGE prices (NSE bhavcopy EQ/BE/BZ, unadjusted), 2019-01-01..2026-06-24 -
  the same 5,537-candidate set as the #227 replay (pipelines/diagnostics/genuine_move_replay.py). On unadjusted
  prices every real share-count event shows up as a gap, which is the case the release must never free (a vendor
  that failed to adjust it).
- Plus forced candidates: every standard_bonus / standard_split / registered_ca event of the E2 audit
  (data_audit/flags.csv) and every demerger-register row, evaluated on its exchange gap even when the gap is
  shallower than the 15% hold threshold.
- Live holds since the CA engine: results/ca_events.jsonl on main (none exist if no scan has run since 2026-11-29).
- Exchange bc table: pipelines/diagnostics/bc_file_cache_2026_12.py output (argv[1]); file_days = its file dates.
- Truth (a REAL corporate action at the gap): any of
    (a) a share-count row in the 2026Q3 NSE corporate-actions harvest (corpactions_raw.parquet), PIT-mapped;
    (b) a share-count row in the bc table itself;
    (c) a demerger-register row;
    (d) an E2 standard_bonus / standard_split / registered_ca event;
  for the symbol or any rename alias, with ex-date within +-3 sessions of the gap (vendor/exchange dating slack).
- Wrong release = released AND real CA. Correct release = released AND not a real CA.
- Comparison: the www rule (#227) as replayed in genuine_move_replay.py; "kept that www would have freed" = held by
  two-source, released by #227.

    python pipelines/diagnostics/ca_release_two_source_2026_12.py BC_ALL.csv OUT_DIR
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nq.data import bhavcopy as BC  # noqa: E402
from nq.data import ca_engine as E  # noqa: E402
from nq.data import ca_release as R  # noqa: E402
from nq.data import genuine_move as GM  # noqa: E402

TRUTH = ROOT / "diagnostics" / "research" / "foundation_audit_2026Q3" / "corpactions_raw.parquet"
FLAGS = ROOT / "diagnostics" / "research" / "2026-12_independent_audit" / "data_audit" / "flags.csv"
REG = ROOT / "data" / "corporate_actions_demerger_register.csv"
import os
LO, HI = os.environ.get("CAR_LO", "2019-01-01"), os.environ.get("CAR_HI", "2026-06-24")
SLACK = 3
# E2 'standard_bonus' rows that the exchange record shows were interim-dividend days, not share-count events
# (PR #272, bc_evidence.csv): not truth.
NOT_CA = {("BRIGADE", "2020-03-23"), ("HAL", "2020-03-23"), ("ONGC", "2020-03-23")}


def main(bc_path: str, out_dir: str) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    b = BC.load(Path(os.environ["CAR_BHAV"]) if os.environ.get("CAR_BHAV") else BC.STORE)
    if b.empty:
        raise SystemExit("no bhavcopy store (data/bhavcopy.parquet is git-ignored; set CAR_BHAV)")
    b = b[b["series"].isin(["EQ", "BE", "BZ"]) & (b["date"] >= pd.Timestamp(LO) - pd.Timedelta(days=20))
          & (b["date"] <= pd.Timestamp(HI))].sort_values(["symbol", "date"]).drop_duplicates(["symbol", "date"])
    ohlcv = {s: g.set_index("date")[["open", "close"]].rename(columns={"open": "Open", "close": "Close"})
             for s, g in b.groupby("symbol")}
    cal = pd.DatetimeIndex(sorted(b["date"].unique()))
    sessions = {s: cal for s in ohlcv}
    opens = b.set_index(["symbol", "date"])["open"].to_dict()
    closes = b.set_index(["symbol", "date"])["close"]
    prevc = b.set_index(["symbol", "date"])["prev_close"] if "prev_close" in b else None

    raw = pd.read_csv(bc_path, dtype=str)
    bc = R.prepare_bc(raw)
    file_days = set(pd.to_datetime(raw["file_date"]).unique())

    ch = E.load_symbol_changes()
    changes = pd.DataFrame({"old": ch["old"], "new": ch["new"], "effective": ch["effective"].dt.strftime("%d-%b-%Y")})

    # ---- candidates
    cands = GM.hold_candidates(ohlcv, LO)
    kind = {(s, d): "hold" for s, d, _, _ in cands}
    forced = []
    fl = pd.read_csv(FLAGS)
    fl = fl[fl["class"].isin(["standard_bonus", "standard_split", "registered_ca"])]
    reg = pd.read_csv(REG, comment="#")
    ev = [(r.symbol, pd.Timestamp(r.date), r["class"]) for _, r in fl.iterrows()]
    ev += [(str(r.ticker).strip(), pd.Timestamp(r.ex_date), "demerger") for _, r in reg.iterrows()
           if pd.notna(r.ex_date) and pd.Timestamp(r.ex_date) <= pd.Timestamp(HI)]
    ev = [e for e in ev if pd.Timestamp(LO) <= e[1] <= pd.Timestamp(HI)]
    for sym, d, k in ev:
        if (sym, d) in kind:
            kind[(sym, d)] = f"hold+{k}"
            continue
        xc = closes.get((sym, d))
        pv = prevc.get((sym, d)) if prevc is not None else None
        kind[(sym, d)] = k
        forced.append((sym, d, None if xc is None else float(xc), None if pv is None or pv != pv else float(pv)))
    allc = cands + forced

    # ---- truth
    names_cache: dict[str, set] = {}

    def names(s):
        if s not in names_cache:
            names_cache[s] = GM.aliases(s, changes)
        return names_cache[s]

    truth: dict[str, list] = {}
    c = pd.read_parquet(TRUTH)
    listing = [{"symbol": str(r.symbol).strip(), "exDate": pd.Timestamp(r.exDate).strftime("%d-%b-%Y"),
                "subject": str(r.subject)} for r in c.itertuples(index=False) if pd.notna(r.exDate)]
    pit = E.announcements_frame(listing, ch)
    for r in pit[pit["kind"].isin(E.SHARE_COUNT_KINDS)].itertuples(index=False):
        truth.setdefault(r.symbol, []).append((pd.Timestamp(r.ex_date), "harvest " + str(r.subject)[:40]))
    for r in bc[bc["purpose"].str.contains(R.SHARE)].itertuples(index=False):
        if pd.notna(r.ex):
            truth.setdefault(r.symbol, []).append((r.ex, "bc " + r.purpose[:40]))
    for sym, d, k in ev:
        if (sym, str(d.date())) in NOT_CA:
            continue
        truth.setdefault(sym, []).append((d, k))

    def real_ca(sym, d):
        i = cal.searchsorted(d)
        lo, hi = cal[max(0, i - SLACK)], cal[min(len(cal) - 1, i + SLACK)]
        for n in names(sym):
            for x, why in truth.get(n, []):
                if lo <= x <= hi:
                    return why
        return None

    # ---- decisions: the owner's pre-stated rule (ORIGINAL) and the lead quant's revision (REVISED)
    rules = {"original": R.two_source_release(allc, bc, file_days, sessions, changes, opens),
             "revised": R.revised_release(allc, bc, file_days, sessions, changes, opens)}

    # ---- www (#227) decisions, as in genuine_move_replay.py
    by_sym: dict[str, list] = {}
    for r in listing:
        by_sym.setdefault(r["symbol"], []).append(r)
    www = {}
    for cand in allc:
        sym = cand[0]
        xc = closes.get((sym, cand[1]))
        bsl = pd.DataFrame({"symbol": [sym], "series": ["EQ"], "date": [cand[1]], "close": [xc]}) if xc is not None             else pd.DataFrame(columns=["symbol", "series", "date", "close"])
        rows = [x for n in names(sym) for x in by_sym.get(n, [])]
        www[(sym, str(cand[1].date()))] = GM.decide_releases([cand], bsl, rows, sessions, changes)[0]["released"]

    from nq.data.membership import load_membership, ticker_in_index_on
    mem = load_membership()
    truth_of = {(s_, d_): real_ca(s_, d_) for s_, d_, _, _ in allc}

    def tally(d, hold_len):
        rel = d[d.released]
        return {"n": int(len(d)), "released": int(len(rel)),
                "correct_releases": int(rel.real_ca.isna().sum()), "wrong_releases": int(rel.real_ca.notna().sum()),
                "held": int((~d.released).sum()), "held_real_ca": int((~d.released & d.real_ca.notna()).sum()),
                "held_no_real_ca": int((~d.released & d.real_ca.isna()).sum()),
                "released_red_ratio_shaped": int(d.get("red", pd.Series(False, index=d.index)).fillna(False).astype(bool).sum()),
                "www_released": int(d.www_227_released.sum()),
                "www_wrong_releases": int((d.www_227_released & d.real_ca.notna()).sum()),
                "kept_that_www_would_free": int((~d.released & d.www_227_released).sum()),
                "released_that_www_kept": int((d.released & ~d.www_227_released).sum()),
                "max_hold_sessions_released": hold_len,
                "max_hold_held": "unbounded: until owner review" if hold_len == R.RECORD_SESSIONS else
                                 "until the CA engine restates; RED issue at the next weekly close"}

    res = {"window": [LO, HI], "bc_files_read": len(file_days), "bc_rows": int(len(bc)), "rules": {}}
    for rule, recs in rules.items():
        for r in recs:
            k = (r["symbol"], pd.Timestamp(r["date"]))
            r["set"] = kind[k]
            r["real_ca"] = truth_of[k]
            r["www_227_released"] = www[(r["symbol"], r["date"])]
            r["in_nifty500"] = bool(ticker_in_index_on(r["symbol"], pd.Timestamp(r["date"]).date(), mem))
        df = pd.DataFrame(recs)
        df.to_csv(out_dir / f"decisions_{rule}.csv", index=False)
        hl = R.RECORD_SESSIONS if rule == "original" else R.CONFIRM_SESSIONS
        hold = df[df.set.str.startswith("hold")]
        events = df[df.set != "hold"]
        res["rules"][rule] = {
            "historical_holds": tally(hold, hl), "known_events": tally(events, hl),
            "known_events_by_class": {k: tally(g, hl) for k, g in events.groupby(events.set.str.replace("hold+", ""))},
            "held_reasons": hold[~hold.released].reason.str.extract(
                r"^(bc entry|pending|bc file missing|gap is CA|no exchange|gap session)")[0].fillna("other").value_counts().to_dict(),
            "wrong_list": df[df.released & df.real_ca.notna()][["symbol", "date", "set", "real_ca", "close_ratio", "in_nifty500"]].to_dict("records"),
            "wrong_in_nifty500": int((df.released & df.real_ca.notna() & df.in_nifty500).sum()),
            "www_wrong_in_nifty500": int((df.www_227_released & df.real_ca.notna() & df.in_nifty500).sum()),
            "pass_zero_wrong": bool(not (df.released & df.real_ca.notna()).any())}
    live = ROOT / "results" / "ca_events.jsonl"
    res["live_holds_since_ca_engine"] = (sum(1 for _ in live.open(encoding="utf-8")) if live.exists() else 0)
    (out_dir / "summary.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    main(*sys.argv[1:3])
