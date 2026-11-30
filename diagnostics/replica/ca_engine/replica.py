"""Blind replica of the corporate-action classification spec (SPEC.md in this folder).

Written from SPEC.md only. Does not import nq/ and did not read the engine, its replay or its tests.

Usage:  python replica.py [--rev 1|2] [--lookback-start YYYY-MM-DD | --full-history]
Default lookback start is 2022-12-01 (a few sessions before 2023-01-02 so first rows have last_close).
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
BHAV = Path("C:/ns-ca/data/bhavcopy.parquet")
CA = Path("C:/ns-ca/diagnostics/research/foundation_audit_2026Q3/corpactions_raw.parquet")
WIN_START = pd.Timestamp("2023-01-01")
WIN_END = pd.Timestamp("2024-12-31")

NUM = r"(\d+(?:\.\d+)?)"
RE_BONUS = re.compile(r"bonus\s*(\d+)\s*:\s*(\d+)")            # 'bonus' immediately followed by A:B
RE_SPLIT = re.compile(
    r"(?:split|splt|sub-division|sub division)"
    r".*?(?:from|frm)\s*\b(?:rs|re)\.?\s*" + NUM +
    r".*?to\s*\b(?:rs|re)\.?\s*" + NUM
)
RE_DIV = re.compile(r"div.*?\b(?:rs|re)\.?\s*" + NUM)          # 'div' substring (covers 'dividend')
WORD_ORDER = [
    ("demerger", "DEMERGER"),
    ("rights", "RIGHTS"),
    ("scheme", "SCHEME"), ("arangement", "SCHEME"), ("arrangement", "SCHEME"), ("amalgamation", "SCHEME"),
    ("capital reduction", "OTHER"), ("consolidation", "OTHER"), ("buy back", "OTHER"), ("buyback", "OTHER"),
]
PRIORITY = {"BONUS": 0, "SPLIT": 0, "DEMERGER": 1, "SCHEME": 1, "RIGHTS": 2, "OTHER": 3, "DIVIDEND": 4}

# Revision 2 (owner hold filter): parsing steps 3 and 5, priority list and rule 2 changed.
WORD_ORDER_V2 = [
    ("demerger", "DEMERGER"),
    ("rights", "RIGHTS"),
    ("scheme", "SCHEME"), ("arangement", "SCHEME"), ("arrangement", "SCHEME"), ("amalgamation", "SCHEME"),
    ("capital reduction", "CAPITAL_REDUCTION"),
    ("consolidation", "CONSOLIDATION"),
    ("buy back", "NONE"), ("buyback", "NONE"),
]
PRIORITY_V2 = {"BONUS": 0, "SPLIT": 0, "DEMERGER": 1, "SCHEME": 1, "CONSOLIDATION": 1, "CAPITAL_REDUCTION": 1,
               "RIGHTS": 2, "DIVIDEND": 4, "NONE": 9}
REV = 1


def parse_subject(subject: str) -> dict:
    s = re.sub(r"\s+", " ", subject).lower()
    m = RE_BONUS.search(s)
    if m and "debenture" not in s and "preference" not in s:
        a, b = int(m.group(1)), int(m.group(2))
        if a + b > 0:
            return {"kind": "BONUS", "factor": b / (a + b), "ratio": f"{a}:{b}", "cash": None}
    m = RE_SPLIT.search(s)
    if m:
        x, y = float(m.group(1)), float(m.group(2))
        if x > 0 and y < x:
            return {"kind": "SPLIT", "factor": y / x, "ratio": f"FV {m.group(1)}->{m.group(2)}", "cash": None}
    for word, kind in (WORD_ORDER_V2 if REV == 2 else WORD_ORDER):
        if word in s:
            return {"kind": kind, "factor": None, "ratio": None, "cash": None}
    m = RE_DIV.search(s)
    if m:
        return {"kind": "DIVIDEND", "factor": None, "ratio": None, "cash": float(m.group(1))}
    return {"kind": "NONE" if REV == 2 else "OTHER", "factor": None, "ratio": None, "cash": None}


def load_announcements() -> dict:
    ca = pd.read_parquet(CA, columns=["symbol", "exDate", "subject"])
    ca["symbol"] = ca["symbol"].astype(str).str.strip()
    ca["subject"] = ca["subject"].astype(str).str.strip()
    ca["exDate"] = pd.to_datetime(ca["exDate"]).dt.normalize()
    ca = ca.dropna(subset=["exDate"])
    ca = ca.drop_duplicates(subset=["symbol", "exDate", "subject"], keep="first")
    out = {}
    for (sym, ex), grp in ca.groupby(["symbol", "exDate"], sort=False):
        parsed = [parse_subject(sub) for sub in grp["subject"]]  # file order preserved
        bs = [p for p in parsed if p["kind"] in ("BONUS", "SPLIT")]
        distinct = []
        for p in bs:
            if p["ratio"] not in [q["ratio"] for q in distinct]:
                distinct.append(p)
        if len(distinct) >= 2:
            f = 1.0
            for p in distinct:
                f *= p["factor"]
            chosen = {"kind": distinct[0]["kind"], "factor": f,
                      "ratio": "*".join(p["ratio"] for p in distinct), "cash": None, "n_combined": len(distinct)}
        else:
            pri = PRIORITY_V2 if REV == 2 else PRIORITY
            chosen = min(parsed, key=lambda p: pri[p["kind"]])  # min() keeps first on ties
        out[(sym, ex)] = chosen
    return out


def load_exchange(lookback_start: pd.Timestamp | None) -> pd.DataFrame:
    bh = pd.read_parquet(BHAV, columns=["date", "symbol", "series", "open", "close"])  # read once
    bh = bh[bh["series"].isin(["EQ", "BE", "BZ"])]
    bh = bh[bh["date"] <= WIN_END]
    if lookback_start is not None:
        bh = bh[bh["date"] >= lookback_start]
    bh = bh.copy()
    bh["symbol"] = bh["symbol"].astype(str)
    bh["date"] = pd.to_datetime(bh["date"]).dt.normalize()
    bh = bh.sort_values(["symbol", "date"], kind="mergesort")
    bh = bh.drop_duplicates(subset=["symbol", "date"], keep="first")
    bh["last_close"] = bh.groupby("symbol")["close"].shift(1)
    bh = bh[(bh["last_close"] > 0) & (bh["open"] > 0)].copy()
    bh["g"] = bh["open"] / bh["last_close"]
    return bh


def classify(ann: dict | None, g: float | None):
    if ann is None:
        return None
    k = ann["kind"]
    if k in ("BONUS", "SPLIT"):
        if g is None:
            return ("PENDING", None)
        if abs(g / ann["factor"] - 1) <= 0.20:
            return ("AUTO_APPLY", ann["factor"])
        return ("HOLD", None)
    if REV == 2:
        if k in ("DEMERGER", "SCHEME", "RIGHTS", "CONSOLIDATION", "CAPITAL_REDUCTION"):
            return ("HOLD", None)
        if k == "NONE":
            return None
    if k in ("DEMERGER", "SCHEME"):
        return ("HOLD", None)
    if k in ("RIGHTS", "OTHER"):
        return ("HOLD", None) if abs(g - 1) > 0.02 else None
    if k == "DIVIDEND":
        return ("DIVIDEND", None)
    return None


def run(lookback_start):
    anns = load_announcements()
    ex = load_exchange(lookback_start)
    win = ex[(ex["date"] >= WIN_START) & (ex["date"] <= WIN_END)]
    rows = []
    seen = set()
    for sym, d, g in zip(win["symbol"], win["date"], win["g"]):
        a = anns.get((sym, d))
        seen.add((sym, d))
        if not (abs(g - 1) > 0.15 or a is not None):
            continue
        res = classify(a, float(g))
        if res is None:
            continue
        rows.append({"symbol": sym, "date": d, "classification": a["kind"], "rule": res[0], "factor": res[1],
                     "g": g, "cash": a.get("cash")})
    for (sym, d), a in anns.items():
        if a["kind"] in ("BONUS", "SPLIT") and WIN_START <= d <= WIN_END and (sym, d) not in seen:
            res = classify(a, None)
            rows.append({"symbol": sym, "date": d, "classification": a["kind"], "rule": res[0], "factor": None,
                         "g": None, "cash": None})
    out = pd.DataFrame(rows).sort_values(["date", "symbol"], kind="mergesort").reset_index(drop=True)
    return out, anns, win


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lookback-start", default="2022-12-01")
    ap.add_argument("--full-history", action="store_true")
    ap.add_argument("--rev", type=int, default=1, choices=[1, 2])
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    global REV
    REV = args.rev
    if args.out is None:
        args.out = str(HERE / ("replica_decisions_v2.csv" if REV == 2 else "replica_decisions.csv"))
    lb = None if args.full_history else pd.Timestamp(args.lookback_start)
    out, anns, win = run(lb)
    csv = out[["symbol", "date", "classification", "rule", "factor"]].copy()
    csv["date"] = csv["date"].dt.strftime("%Y-%m-%d")
    csv["factor"] = csv["factor"].map(lambda v: "" if v is None or pd.isna(v) else f"{v:.6f}")
    csv.to_csv(args.out, index=False)
    print("rows", len(csv))
    print(out["rule"].value_counts().to_string())
    print(out["classification"].value_counts().to_string())
    print(pd.crosstab(out["classification"], out["rule"]).to_string())
    combined = {k: v for k, v in anns.items() if v.get("n_combined")}
    print("combined B/S days (all dates):", len(combined),
          [(k[0], k[1].date(), v["ratio"]) for k, v in combined.items() if WIN_START <= k[1] <= WIN_END])


if __name__ == "__main__":
    main()
