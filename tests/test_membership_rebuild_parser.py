"""Parser and roll logic of pipelines/build/build_nifty500_membership_rebuilt.py, on synthetic text only (no data
files, no network). The rebuilt membership file itself is read by nothing in the engine."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines" / "build"))
import build_nifty500_membership_rebuilt as B  # noqa: E402

TEXT = """PRESS RELEASE
These changes shall become effective from March 31, 2017 (close of March 30, 2017).
1) NIFTY 50 Index
The following companies are being excluded:
Sr. No. Company Name Symbol
1 Bharat Heavy Electricals Ltd. BHEL
2) NIFTY 500 Index
The following companies are being excluded:
Sr.
No. Company Name Symbol
1 Alok Industries Ltd. ALOKTEXT
2 Linde India Ltd. LINDEINDIA 2
3
Johnson Controls - Hitachi Air Conditioning India
Ltd. JCHAC
The following companies are being included:
Sr. No. Company Name Symbol
1 BSE Ltd. BSE
2 Mahindra & Mahindra Ltd. M&M
3 Future Retail Ltd.* FRETAIL
* Excluded on account of inclusion in NIFTY 500
3) NIFTY500 Multicap 50:25:25
The following company is being included:
Sr. No. Company Name Symbol
1 Other Ltd. OTHER
"""


def test_section_parse_symbols_and_date():
    ev, info = B.parse_release("x.pdf", TEXT, None)
    drops = [e["symbol_raw"] for e in ev if e["action"] == "drop"]
    adds = [e["symbol_raw"] for e in ev if e["action"] == "add"]
    assert drops == ["ALOKTEXT", "LINDEINDIA", "JCHAC"]       # page number stripped; wrapped row kept
    assert adds == ["BSE", "M&M", "FRETAIL"]                   # NIFTY 50 and NIFTY500 Multicap sections ignored
    assert {e["effective"] for e in ev} == {pd.Timestamp("2017-03-31")}
    assert info["unparsed_rows"] == []


def test_remark_table_revocations():
    t = ("These changes shall become effective from March 28, 2024 (close of March 27, 2024).\n"
         "Sr.\nNo. Index Name Security Name Symbol Remarks\n1 Nifty 500 \nIndian Renewable Energy Dev. \n"
         "Agency Ltd. IREDA Inclusion revoked \nV-Guard Industries Ltd. VGUARD Exclusion revoked \n"
         "2 Nifty Midcap 150 \nBSE Ltd. BSE Inclusion \n")
    ev, _ = B.parse_release("y.pdf", t, None)
    assert [(e["symbol_raw"], e["action"]) for e in ev] == [("IREDA", "revoke_add"), ("VGUARD", "revoke_drop")]


def test_roll_backward_and_forward():
    ev = pd.DataFrame([
        {"ticker": "NEW", "action": "add", "effective": pd.Timestamp("2020-03-27")},
        {"ticker": "OLD", "action": "drop", "effective": pd.Timestamp("2020-03-27")},
        {"ticker": "LATE", "action": "add", "effective": pd.Timestamp("2026-03-30")},
        {"ticker": "NEW", "action": "drop", "effective": pd.Timestamp("2026-03-30")},
    ])
    states, issues = B.roll(ev, {"A", "NEW"})
    assert issues == []
    assert states[0][1] == {"A", "OLD"}                         # before 2020-03-27
    assert states[1] == (pd.Timestamp("2020-03-27"), {"A", "NEW"})
    assert states[-1] == (pd.Timestamp("2026-03-30"), {"A", "LATE"})
