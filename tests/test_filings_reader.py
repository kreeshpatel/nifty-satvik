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
    ("Default on Payment of Interest/Repayment of Principal amount on Loans",
     "The company has defaulted on payment of interest on NCDs due on 15 December", "RED", "default_or_d_rating"),
    ("Updates", "Order received from SEBI imposing a penalty", "RED", "regulator_order"),
    ("Updates", "Adjudication order passed by the Securities and Exchange Board of India", "RED", "regulator_order"),
    # second review: a hedge later in a real disclosure must not hide it
    ("Updates", "Income tax search at company premises; no material impact on operations", "RED", "tax_search"),
    ("Updates", "Forensic audit initiated by lenders; company not aware of any irregularity", "RED", "fraud_forensic"),
    ("Updates", "NCLT admitted the application; resolution plans to be invited", "RED", "insolvency"),
    ("Updates", "NSE suspends trading in the shares", "RED", "trading_suspended"),
    # owner's check 2026-12-21: a negation in another sentence, or on an earlier match, must not hide a later event
    ("Updates", "The company has no further update. Income tax search conducted at premises", "RED", "tax_search"),
    ("Updates", "No impact on business expected. Pledge invoked by lender on promoter shares", "RED", "pledge_invoked"),
    ("Updates", "No invocation of pledge in Q1; pledge invoked by lender on 12 Dec", "RED", "pledge_invoked"),
    ("Resignation", "Auditor resigned citing preoccupation", "RED", "auditor_resignation"),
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
# Added after first look (lead-quant review of #313, defects 1-6): each read RED (or AMBER) before the fix. They must
# now stay open (model, or AMBER "not classified" with the model off), never RED.
OPEN = [
    ("Updates", "Company has informed the Exchange about suspension of operations at its plant for maintenance"),
    ("Updates", "Penalty levied by the GST department, disclosed under SEBI Listing Obligations Regulations"),
    ("Default on Payment of Interest/Repayment of Principal amount on Loans", "Nil"),
    ("Default on Payment of Interest/Repayment of Principal amount on Loans", ""),
    ("Updates", "No Default Statement for the quarter ended September 30, 2026"),
    ("Resignation", "Resignation of the internal auditor"), ("Resignation", "Resignation of the secretarial auditor"),
    ("Updates", "Acquisition of XYZ Ltd under IBC through a resolution plan approved by NCLT"),
    ("Updates", "No invocation of pledge has taken place"),
    ("Credit Rating", "Outlook revised to Positive from Negative"),
    ("Clarification", "The company is not aware of any income tax search"),
]


def test_closed_list_keywords():
    for cat, text, lab, kind in POS:
        assert R.label_keywords(cat, text) == (lab, kind), (cat, text)
    for cat, text in NEG:
        assert R.label_keywords(cat, text)[0] != "RED", (cat, text)
    for cat, text in OPEN:
        assert R.label_keywords(cat, text) == (None, None), (cat, text)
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


def test_open_rows_are_retried_once_the_model_is_on():
    rows = [_an("AAA", "Updates", "Clarification on news item")]
    e, seen, _ = R.run(D, rows, {"AAA"}, {}, [])
    assert e["labels"][0]["kind"] == "not_classified"
    e2, _, _ = R.run(D, rows, {"AAA"}, seen, [])                       # model still off: not repeated
    assert e2["labels"] == []
    fc = FakeClient({"labels": [{"i": 0, "label": "OTHER", "kind": "other", "reason": "routine"}]})
    e3, seen3, _ = R.run(D, rows, {"AAA"}, seen, [], client=fc, ai_on=True)
    assert fc.calls == 1 and e3["labels"][0]["label"] == "OTHER"
    assert e3["counts"]["new"] == 0 and e3["counts"]["retried"] == 1
    e4, _, _ = R.run(D, rows, {"AAA"}, seen3, [], client=FakeClient({"labels": []}), ai_on=True)
    assert e4["labels"] == []                                           # labelled now: never asked again


def test_same_day_rerun_adds_spend_and_replaces_relabelled_rows(tmp_path, monkeypatch):
    for n in ("OUT", "SEEN", "COST_LOG"):
        monkeypatch.setattr(R, n, tmp_path / n)
    rows = [_an("AAA", "Updates", "Clarification on news item")]
    fc = FakeClient({"labels": []})
    e, seen, cost = R.run(D, rows, {"AAA"}, {}, [], client=fc, ai_on=True)
    R.write(e, seen, cost)
    fc2 = FakeClient({"labels": [{"i": 0, "label": "OTHER", "kind": "other", "reason": "routine"}]})
    e2, seen2, cost2 = R.run(D, rows, {"AAA"}, seen, cost, client=fc2, ai_on=True)
    R.write(e2, seen2, cost2)
    day = json.loads((tmp_path / "OUT").read_text())["days"][D]
    assert day["ai"]["calls"] == 2 and len(day["labels"]) == 1 and day["labels"][0]["label"] == "OTHER"
    assert len((tmp_path / "COST_LOG").read_text().splitlines()) == 2
