"""The card's BUY band is buy_zone_low..buy_zone_high (owner 2026-11-30). entry_low/entry_high is the whole
signal-week candle, whose low is the stop; it must never be printed as the buy band. J&KBANK 2026-11-27:
buy zone 166.39-168.00, candle 145.25-168.00, no-chase above 171.38."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

JK = {"ticker": "J&KBANK", "signal_date": "2026-11-27", "entry_low": 145.25, "entry_high": 168.0, "buy_zone_low": 166.39,
      "buy_zone_high": 168.0, "no_chase_above": 171.38, "entry": 166.39, "stop": 149.75, "target": 199.67,
      "grade": "A", "status": "FRESH", "tier": "signal"}


def test_decision_memo_prints_the_buy_zone():
    import gen_decision_memo as M
    m = M.build_memo(JK)
    txt = json.dumps(m)
    assert "[166.39, 168.0]" in txt and "[145.25, 168.0]" not in txt.split('"signal_week_range"')[0]
    assert m["plan"]["entry_band"] == [166.39, 168.0]


def test_issued_calls_record_carries_the_card_buy_zone_and_no_chase():
    rec = json.loads((FROZEN / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    r = [x for x in rec["rows"] if x["id"] == "J&KBANK:2026-11-27"][0]
    assert (r["buy_zone_low"], r["buy_zone_high"], r["no_chase_above"]) == (166.39, 168.0, 171.38)
    assert (r["band_low"], r["band_high"]) == (145.25, 168.0)       # the engine's fill band is unchanged
    # The snapshot follows the committed record. The card was written while its window was open
    # (sessions_left 5); the 2026-12-05 scan records it FILLED at the 2026-12-01 open, 156.70, and a filled call
    # has no sessions left. The buy zone and no-chase level are the card's and do not change with the state.
    # The call has since moved on (EXITED by 2026-12-21); the fill it records does not change.
    assert r["state"] in ("FILLED", "EXITED") and (r["entry_date"], r["fill_price"]) == ("2026-12-01", 156.7)
    assert r["sessions_left"] is None and r["window_sessions"] is None
