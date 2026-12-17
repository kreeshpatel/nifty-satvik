"""Filings reader 7a (swing desk step 3): closed-list keyword labels, dedupe, hard call cap, cost log, model off by
default, fail-open. Hermetic: a fake client, no network."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
import filings_reader as R  # noqa: E402

D = "2026-12-17"


def _an(sym, cat, text="", d=D):
    return {"symbol": sym, "category": cat, "text": text, "file_date": d, "source": "nse_archive_pr_an"}


POS = [  # (category, text, label, kind)
    ("Resignation of Statutory Auditors", "", "RED", "auditor_resignation"),
    ("Updates", "Initiation of forensic audit by the lenders", "RED", "fraud_forensic"),
    ("Default on Payment of Interest/Repayment of Principal amount on Loans", "", "RED", "default_or_d_rating"),
    ("Credit Rating", "CARE has revised the rating to D", "RED", "default_or_d_rating"),
    ("Updates", "NCLT admitted the petition and initiated CIRP", "RED", "insolvency"),
    ("Action(s) initiated or orders passed", "SEBI passed an order debarring the promoters", "RED", "regulator_order"),
    ("Disclosure", "Invocation of pledge of promoter shares", "RED", "pledge_invoked"),
    ("Updates", "Income Tax search at the company's premises", "RED", "tax_search"),
    ("Cessation", "Resignation of Mr X as Chief Financial Officer", "AMBER", "key_officer_resignation"),
    ("Credit Rating", "ICRA downgraded the rating to BBB", "AMBER", "rating_cut"),
]
NEG = [  # harmless or ordinary: never RED
    ("Trading Window", "Closure of trading window"), ("Copy of Newspaper Publication", ""),
    ("Analysts/Institutional Investor Meet/Con. Call Updates", "Schedule of meet"),
    ("Credit Rating", "CRISIL reaffirmed AA+ with stable outlook"),
    ("Updates", "Receipt of an order worth Rs 450 crore from NHAI"),
    ("Outcome of Board Meeting", "Approved the results for the quarter ended September 30, 2026"),
    ("Updates", "Disclosure under Regulation 30 of SEBI (LODR) Regulations - receipt of order from NTPC"),
    ("Bagging/Receiving of orders/contracts", "Intimation under SEBI (Listing Obligations and Disclosure Requirements) "
                                              "Regulations, 2015 regarding receipt of work order worth Rs 120 crore"),
    ("Disclosure under SEBI (SAST) Regulations", "Acquisition of shares by an investor"),
    ("Shareholders meeting", "Scrutinizer report; resolution for appointment of statutory auditors"),
]


def test_closed_list_keywords():
    for cat, text, lab, kind in POS:
        assert R.label_keywords(cat, text) == (lab, kind), (cat, text)
    for cat, text in NEG:
        assert R.label_keywords(cat, text)[0] != "RED", (cat, text)
    assert R.label_keywords("Trading Window", "")[0] == "OTHER"


def test_the_method_file_holds_the_same_closed_list():
    m = (ROOT / "diagnostics" / "research" / "2026-12_filings_reader_METHOD.md").read_text()
    for k, _ in R.RED_RULES + R.AMBER_RULES:
        assert f"`{k}`" in m, k


def test_only_held_or_called_names_and_dedupe():
    rows = [_an("AAA", "Resignation of Statutory Auditors"), _an("ZZZ", "Resignation of Statutory Auditors")]
    e, seen, cost = R.run(D, rows, {"AAA"}, {}, [])
    assert [x["symbol"] for x in e["labels"]] == ["AAA"] and e["counts"]["RED"] == 1 and cost == []
    e2, _, _ = R.run(D, rows, {"AAA"}, seen, [])
    assert e2["labels"] == [] and e2["counts"]["new"] == 0


def test_model_off_by_default_reads_open_rows_amber(monkeypatch):
    monkeypatch.delenv("FILINGS_AI", raising=False)
    assert not R.ai_enabled()
    e, _, cost = R.run(D, [_an("AAA", "Updates", "Clarification on news item")], {"AAA"}, {}, [])
    x = e["labels"][0]
    assert (x["label"], x["kind"], x["by"]) == ("AMBER", "not_classified", "none") and cost == []
    assert "off" in e["ai"]["note"]


class FakeClient:
    def __init__(self, reply, tin=1000, tout=200, stop="end_turn"):
        self.calls = 0
        self.reply, self.tin, self.tout, self.stop = reply, tin, tout, stop
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        self.kw = kw
        return SimpleNamespace(stop_reason=self.stop, usage=SimpleNamespace(input_tokens=self.tin, output_tokens=self.tout),
                               content=[SimpleNamespace(type="text", text=json.dumps(self.reply))])


def test_model_labels_open_rows_in_one_call_and_logs_cost():
    rows = [_an("AAA", "Updates", "Clarification sought by exchange"), _an("BBB", "Updates", "Some other news")]
    fc = FakeClient({"labels": [{"i": 0, "label": "OTHER", "kind": "other", "reason": "routine"},
                                {"i": 1, "label": "RED", "kind": "fraud_forensic", "reason": "x"}]})
    e, _, cost = R.run(D, rows, {"AAA", "BBB"}, {}, [], client=fc, ai_on=True)
    assert fc.calls == 1 and fc.kw["model"] == "claude-haiku-5-5"
    assert {x["symbol"]: x["label"] for x in e["labels"]} == {"AAA": "OTHER", "BBB": "RED"}
    assert len(cost) == 1 and cost[0]["usd"] == round(1000 / 1e6 * 0.10 + 200 / 1e6 * 0.50, 6)


def test_the_cap_holds():
    rows = [_an(f"S{i}", "Updates", f"news {i}") for i in range(5)]
    fc = FakeClient({"labels": []})
    old = R.MAX_ROWS_PER_CALL
    R.MAX_ROWS_PER_CALL = 1
    try:
        e, _, cost = R.run(D, rows, {f"S{i}" for i in range(5)}, {},
                           [{"date": D, "calls": R.MAX_CALLS_PER_DAY - 2, "usd": 0.0}], client=fc, ai_on=True)
    finally:
        R.MAX_ROWS_PER_CALL = old
    assert fc.calls == 2 and e["ai"]["cap_hit"] and len(cost) == 2
    assert sum(1 for x in e["labels"] if x["kind"] == "not_classified") == 5     # empty replies: all stay open
    fc2 = FakeClient({"labels": []})
    e2, _, _ = R.run(D, rows, {f"S{i}" for i in range(5)}, {}, [{"date": "2026-12-01", "calls": 1, "usd": 3.0}],
                     client=fc2, ai_on=True)
    assert fc2.calls == 0 and e2["ai"]["cap_hit"]                                # monthly dollar ceiling


def test_bad_model_output_and_errors_fail_open():
    rows = [_an("AAA", "Updates", "Something")]

    class Boom(FakeClient):
        def create(self, **kw):
            raise RuntimeError("down")
    e, _, cost = R.run(D, rows, {"AAA"}, {}, [], client=Boom(None), ai_on=True)
    assert e["labels"][0]["kind"] == "not_classified" and "failed" in e["ai"]["note"] and cost == []
    fc = FakeClient("not json at all")
    e, _, cost = R.run(D, rows, {"AAA"}, {}, [], client=fc, ai_on=True)
    assert e["labels"][0]["kind"] == "not_classified" and len(cost) == 1


def test_unreachable_feed_is_data_missing():
    e, _, _ = R.run(D, None, {"AAA"}, {}, [])
    assert e["data_missing"] and e["labels"] == []


def test_no_key_shaped_strings_and_no_trading_imports():
    src = (ROOT / "scripts" / "filings_reader.py").read_text()
    assert "sk-ant-" not in src
    for bad in ("nq.engine", "run_bhanushali", "models.bhanushali"):
        assert bad not in src
