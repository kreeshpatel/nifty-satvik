"""Corporate-action factor corrections (owner item D, 2026-12-04): each corrected event restates correctly from its
exchange record, and agrees with the vendor's measured adjustment."""
from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest

from nq.data import ca_engine as E

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "data" / "corporate_actions_factor_corrections.csv"


def _rows():
    lines = [ln for ln in FILE.read_text(encoding="utf-8").splitlines() if not ln.startswith("#")]
    return list(csv.DictReader(lines))


def _rights_factor(n_new: int, m_held: int, issue: float, p_cum: float) -> float:
    return (m_held * p_cum + n_new * issue) / ((m_held + n_new) * p_cum)


def test_eleven_events_one_row_each():
    rows = _rows()
    assert len(rows) == 11 and len({(r["symbol"], r["ex_date"]) for r in rows}) == 11


@pytest.mark.parametrize("r", _rows(), ids=lambda r: r["symbol"])
def test_factor_follows_from_the_exchange_record(r):
    f, basis = float(r["factor"]), r["factor_basis"]
    if basis.startswith("bonus"):
        a, b = map(int, re.search(r"(\d+):(\d+)", basis).groups())
        assert f == pytest.approx(E.bonus_factor(a, b), abs=1e-6)
        assert E.parse_announcement(r["record"].split(" (")[0])["factor"] == pytest.approx(f, abs=1e-6)
    elif basis.startswith("rights"):
        n, m = map(int, re.search(r"(\d+):(\d+)", basis).groups())
        issue = float(re.search(r"@ ([\d.]+)", basis).group(1))
        p_cum = float(re.search(r"P_cum ([\d.]+)", basis).group(1))
        assert f == pytest.approx(_rights_factor(n, m, issue, p_cum), abs=1e-5)
    elif basis == "none":
        assert f == 1.0 and r["true_kind"] == "NONE" and "DIV" in r["record"]
    else:
        assert basis == "demerger" and r["true_kind"] == "DEMERGER"


@pytest.mark.parametrize("r", [x for x in _rows() if x["factor_basis"] != "none"], ids=lambda r: r["symbol"])
def test_corrected_factor_agrees_with_the_vendor(r):
    assert abs(float(r["factor"]) / float(r["vendor_factor"]) - 1) <= 0.005


@pytest.mark.parametrize("r", _rows(), ids=lambda r: r["symbol"])
def test_the_gap_test_factor_was_a_standard_ratio_and_is_replaced(r):
    assert E.match_standard(float(r["gap_test_factor"]), tol=1e-6) is not None
    assert abs(float(r["gap_test_factor"]) / float(r["factor"]) - 1) > 0.005


@pytest.mark.parametrize("r", [x for x in _rows() if x["true_kind"] in ("BONUS", "RIGHTS", "DEMERGER")],
                         ids=lambda r: r["symbol"])
def test_a_held_position_restates_with_the_corrected_factor(r):
    f = float(r["factor"])
    pos = {"shares": 100.0, "entry": 500.0, "stop": 450.0, "target": 600.0}
    out = E.apply_split_or_bonus(pos, f)
    assert out["shares"] == pytest.approx(100.0 / f)
    assert out["entry"] == pytest.approx(500.0 * f) and out["stop"] == pytest.approx(450.0 * f)
    assert out["shares"] * out["entry"] == pytest.approx(pos["shares"] * pos["entry"])   # rupee cost unchanged
