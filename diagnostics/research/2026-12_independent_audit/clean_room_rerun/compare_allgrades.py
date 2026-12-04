"""Lead-quant item 4 (2026-12-04): identical-trade % on the ALL-GRADES uncapped signal list, engine's own (vendor)
prices, to separate rule differences from the Grade-A top-5 rank cascade. Both ledgers are uncapped (no cash, no
seat limit); both still hold one position per name. Also reports identical % among COMMON ENTRIES (same name, same
entry date), where neither the rank cascade nor per-name blocking can differ, so any mismatch there is a rule
difference. Same pre-stated window, key and identity definition as compare.py.

    python compare_allgrades.py ENGINE_ALLGRADES.csv
"""
import json
import sys
from pathlib import Path

import pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import compare as C  # noqa: E402
import swing_clean_room as cr  # noqa: E402

amap, _ = cr.load_alias_groups()
res = {}
for tag, eng in (("A", C.ENGINE), ("ALL", Path(sys.argv[1]))):
    C.ENGINE = eng
    e = C.prep_engine(amap)
    m = pd.read_csv(H / f"trades_P2_disc_{tag}_v2_vendor.csv")
    D, s = C.compare(m, e, C.REASON_MAP, tag=f"P2_disc_{tag}_v2_vendor|primary")
    s = {k: v for k, v in s.items() if not k.startswith("rbook_yearly")}
    s["identical_of_common_entries"] = round(s["identical"] / s["matched_pairs"], 4) if s["matched_pairs"] else None
    res[tag] = s
(H / "comparison_allgrades.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
print(json.dumps(res, indent=1, default=float))
