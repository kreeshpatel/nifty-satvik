"""The complete demerger register — the enforceability prerequisite for binder §10.

The pinned data applies BOTH demerger conventions: 22 events back-adjusted (total-return), 15 left
as cliffs (listed-entity). Either is defensible; both is not. The October decision cannot be
enforced while the committed reference names only 4 of 37 events, so the register enumerates them.

These tests exist to keep the register **descriptive**. The temptation it must survive is someone
filling in the `convention` column — which would be the owner's decision taken by a data edit.
"""
from __future__ import annotations

import csv
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "data" / "corporate_actions_demerger_register.csv"
PRESCRIPTIVE = ROOT / "data" / "corporate_actions_demergers.csv"

VALID_TREATMENTS = {"BACK_ADJUSTED", "LEFT_AS_CLIFF", "UNRESOLVED", "NOT_IN_VENDOR_CACHE"}
# AUDIT MISS (2026-12-04, fault register row 23): demergers inside the harvest window that the audit omitted, found
# by the independent audit. Each must cite the exchange record it was read from.
AUDIT_MISS = "AUDIT MISS:"


def _rows() -> list[dict]:
    if not REGISTER.exists():
        pytest.skip("demerger register not present in this checkout")
    lines = [ln for ln in REGISTER.read_text(encoding="utf-8").splitlines()
             if not ln.startswith("#")]
    return list(csv.DictReader(lines))


AUDIT_SOURCE = "2026Q3 foundation audit"
AUDIT_EVENTS, AUDIT_NAMES = 37, 35          # what the frozen harvest (to 2026-06-24) measured


def _audit_rows() -> list[dict]:
    """Rows measured by the frozen audit, as distinct from post-harvest additions.

    The counts below are pinned against the AUDIT, not against the file. The register legitimately
    grows when a corporate action lands after the harvest window (the first was HEG's 2026-09-07
    demerger, carried in data/corporate_actions_post_harvest.csv). Pinning the file total made the
    audit's guarantee and a real new event indistinguishable — one is drift, the other is the file
    doing its job, and a test that cannot tell them apart gets edited until it stops complaining.
    """
    return [r for r in _rows() if AUDIT_SOURCE in r["source"]]


def test_the_audit_rows_are_complete_and_shaped():
    rows = _audit_rows()
    assert len(rows) == AUDIT_EVENTS, (
        f"the audit measured {AUDIT_EVENTS} demergers; {len(rows)} audit-sourced rows are in the "
        f"register. Post-harvest additions carry their own source and are not counted here.")
    assert len({r["ticker"] for r in rows}) == AUDIT_NAMES
    for r in _rows():
        assert r["ticker"] and r["ex_date"]
        assert r["vendor_treatment"] in VALID_TREATMENTS, r


def test_post_harvest_rows_are_sourced_and_dated_after_the_harvest():
    """Anything not from the audit must say where it came from and must genuinely be outside the
    harvest window — otherwise it is a duplicate of a row the audit already measured."""
    for r in _rows():
        if AUDIT_SOURCE in r["source"]:
            continue
        if r["source"].startswith(AUDIT_MISS):
            assert "bc file" in r["source"] and r["ex_date"] <= "2026-06-24", r
            continue
        assert len(r["source"].strip()) > 60, f"{r['ticker']}: post-harvest row lacks a real source"
        assert r["ex_date"] > "2026-06-24", (
            f"{r['ticker']} {r['ex_date']} is inside the audit window — it should come from the "
            f"audit, not from the addendum")


def test_convention_is_undecided_everywhere():
    """The whole point. Populating this column IS the binder §10 decision; it may not arrive by
    data entry, by a helpful default, or by a build step."""
    rows = _rows()
    values = {r["convention"] for r in rows}
    assert values == {"UNDECIDED"}, (
        f"convention column carries {sorted(values)} — a convention has been applied to the data "
        "without an owner decision. Binder section 10 is the only thing that may change this.")


def test_both_conventions_are_present_which_is_the_finding():
    """If this ever passes with one treatment, the data changed and the binder item is stale."""
    treatments = [r["vendor_treatment"] for r in _audit_rows()]
    assert treatments.count("BACK_ADJUSTED") == 22
    assert treatments.count("LEFT_AS_CLIFF") == 15


def test_a_single_name_carries_both_treatments():
    """AARTIIND has two demergers handled two ways — the cleanest demonstration that the pin is not
    merely inconsistent across names but within one series."""
    rows = _rows()
    by_name: dict[str, set] = {}
    for r in rows:
        by_name.setdefault(r["ticker"], set()).add(r["vendor_treatment"])
    both = sorted(n for n, t in by_name.items() if len(t) > 1)
    assert both == ["AARTIIND"], both


def test_the_prescriptive_file_is_untouched():
    """`nq.data.ohlcv` reads the OTHER file to decide cleaning. Extending it would apply the
    listed-entity convention to all 37 events — i.e. decide §10 by editing a data file."""
    body = [ln for ln in PRESCRIPTIVE.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")]
    assert body[0].startswith("ticker,date")
    assert len(body) - 1 == 4, (
        f"the prescriptive demerger reference has {len(body) - 1} rows, expected 4. If this grew, a "
        "convention was applied to the live cleaner without an ADR.")


def test_the_two_files_are_not_confused_for_each_other():
    """A reader must be able to tell which one drives behaviour."""
    head = REGISTER.read_text(encoding="utf-8")[:1200]
    assert "DESCRIPTIVE, NOT PRESCRIPTIVE" in head
    assert "corporate_actions_demergers.csv" in head, "must point at the file that IS read"
