"""Owner decision 5 (2026-12-04): the exporter's mislabelled `grade` column is `first_day_fill`.

The column never held the scan's Grade-A label. It records whether the entry filled on the first session of the
signal's buy window (diagnostics/research/2026-12_grade_column). The rename changes no value and no study."""
import ast
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "research" / "substrate" / "tv_review" / "all_trades_uncapped.csv"
EXPORTER = ROOT / "pipelines" / "report" / "export_all_trades.py"


def _cols():
    tree = ast.parse(EXPORTER.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "COLS":
            return ast.literal_eval(node.value)
    raise AssertionError("COLS not found in the exporter")


def test_exporter_writes_first_day_fill_not_grade():
    cols = _cols()
    assert "first_day_fill" in cols and "grade" not in cols
    assert 't["grade"]' not in EXPORTER.read_text(encoding="utf-8")


def test_committed_substrate_uses_the_new_column_with_boolean_values():
    t = pd.read_csv(CSV)
    assert "grade" not in t.columns and t.columns[1] == "first_day_fill"
    assert t["first_day_fill"].dtype == bool


def test_rename_changed_no_value():
    # the pre-rename file had 809 "A" and 162 "B" rows; the mapping A->True, B->False is one to one
    t = pd.read_csv(CSV)
    assert len(t) == 971
    assert int(t["first_day_fill"].sum()) == 809 and int((~t["first_day_fill"]).sum()) == 162
