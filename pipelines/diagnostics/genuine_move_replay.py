"""MEASUREMENT: replay of the LIVE GENUINE_MOVE release rule (nq/data/genuine_move.py, PR #227) over 2019-01..2026-06-24,
side by side with the PR #226 rule, using the live module's own decide_releases.

Method (fixed before results):
- Candidates: GM.hold_candidates on exchange prices (NSE bhavcopy, EQ/BE/BZ) - sessions whose open or close is
  >= 15% below the previous close. ASSUMPTION: no point-in-time vendor history exists, so the exchange series
  stands in for the vendor; the "vendor and exchange agree within 1%" leg therefore always passes.
- Announcements: the NSE corporate-actions harvest (corpactions_raw.parquet, ex-dates to 2026-06-24) as the
  listing API returns them - CURRENT tickers. The exchange bc file is NOT replayed (no 2019-26 archive of it is
  held); it can only add blocking events, so the #227 release count here is an upper bound and its wrongly-released
  count an upper bound too.
- #227 rule = decide_releases(..., changes = NSE symbolchange.csv) (rename aliases). #226 rule = the same call
  with changes=None (exact ticker only), which is #226's matching.
- Wrongly released real corporate action: a released (symbol, session) where a share-count-changing event,
  mapped to the ticker in force on its ex-date, falls ON that session. Near events (within 30 sessions, not on
  it) are listed separately.
- Monotonicity check: every #227 release must also be a #226 release.

    python pipelines/diagnostics/genuine_move_replay.py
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
from nq.data import genuine_move as GM  # noqa: E402

TRUTH = ROOT / "diagnostics" / "research" / "foundation_audit_2026Q3" / "corpactions_raw.parquet"
OUT = ROOT / "diagnostics" / "research" / "explore" / "2026-11-29_genuine_move_replay_227.json"
LO, HI = "2019-01-01", "2026-06-24"


def main() -> dict:
    b = BC.load()
    b = b[b["series"].isin(["EQ", "BE", "BZ"]) & (b["date"] >= pd.Timestamp(LO) - pd.Timedelta(days=20))
          & (b["date"] <= pd.Timestamp(HI))].sort_values(["symbol", "date"]).drop_duplicates(["symbol", "date"])
    ohlcv = {s: g.set_index("date")[["open", "close"]].rename(columns={"open": "Open", "close": "Close"})
             for s, g in b.groupby("symbol")}
    cands = GM.hold_candidates(ohlcv, LO)
    sessions = {s: pd.DatetimeIndex(df.index) for s, df in ohlcv.items()}
    c = pd.read_parquet(TRUTH)
    listing = [{"symbol": str(r.symbol).strip(), "exDate": pd.Timestamp(r.exDate).strftime("%d-%b-%Y"),
                "subject": str(r.subject)} for r in c.itertuples(index=False) if pd.notna(r.exDate)]
    by_sym: dict[str, list] = {}
    for r in listing:
        by_sym.setdefault(r["symbol"], []).append(r)
    ch = E.load_symbol_changes()
    changes = pd.DataFrame({"old": ch["old"], "new": ch["new"], "effective": ch["effective"].dt.strftime("%d-%b-%Y")})
    closes = b.set_index(["symbol", "date"])["close"]
    rel = {"226": set(), "227": set()}
    for cand in cands:
        sym = cand[0]
        xc = closes.get((sym, cand[1]))
        bslice = pd.DataFrame({"symbol": [sym], "series": ["EQ"], "date": [cand[1]], "close": [xc]}) if xc is not None             else pd.DataFrame(columns=["symbol", "series", "date", "close"])
        for rule, chg in (("226", None), ("227", changes)):
            names = GM.aliases(sym, chg)
            rows = [x for n in names for x in by_sym.get(n, [])]
            r = GM.decide_releases([cand], bslice, rows, sessions, chg)[0]
            if r["released"]:
                rel[rule].add((sym, r["date"]))
    pit = E.announcements_frame([{"symbol": r["symbol"], "exDate": r["exDate"], "subject": r["subject"]} for r in listing], ch)
    share = pit[pit["kind"].isin(E.SHARE_COUNT_KINDS)]
    on_day = {(r.symbol, str(pd.Timestamp(r.ex_date).date())): r.subject for r in share.itertuples(index=False)}
    share_by = {}
    for r in share.itertuples(index=False):
        share_by.setdefault(r.symbol, []).append(pd.Timestamp(r.ex_date))
    out = {"window": [LO, HI], "hold_candidates": len(cands)}
    for rule in ("226", "227"):
        wrong = sorted(f"{s} {d} {on_day[(s, d)][:50]}" for s, d in rel[rule] if (s, d) in on_day)
        near = []
        for s, d in rel[rule]:
            if (s, d) in on_day:
                continue
            sess = list(sessions[s]); i = sess.index(pd.Timestamp(d))
            lo_, hi_ = sess[max(0, i - 30)], sess[min(len(sess) - 1, i + 30)]
            if any(lo_ <= x <= hi_ for x in share_by.get(s, [])):
                near.append(f"{s} {d}")
        out[f"rule_{rule}"] = {"released": len(rel[rule]), "wrongly_released_real_corporate_actions": len(wrong),
                               "wrong_list": wrong, "near_event_within_30_sessions": len(near), "near_list": sorted(near)}
    out["monotonic_227_subset_of_226"] = rel["227"] <= rel["226"]
    out["released_by_226_not_227"] = len(rel["226"] - rel["227"])
    out["released_by_227_not_226"] = sorted(f"{s} {d}" for s, d in rel["227"] - rel["226"])
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if not kk.endswith("_list")})
                      for k, v in out.items()}, indent=1))
    print("wrong_226:", out["rule_226"]["wrong_list"][:30])
    print("wrong_227:", out["rule_227"]["wrong_list"])
    return out


if __name__ == "__main__":
    main()
