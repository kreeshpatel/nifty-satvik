"""The strategy-lab registry holds drafts only until the owner signs an entry."""
from __future__ import annotations

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
REG = Path(__file__).resolve().parent.parent / "forward" / "strategy_lab" / "registry.yaml"
NEED = ("id", "origin", "name", "family", "reason", "rules", "prior", "data_missing", "enabled")
FAMILIES = {"underreaction", "forced flows", "information", "risk premium", "overreaction", "crowd type", "execution-cost", "risk control"}


def test_every_entry_is_a_complete_unsigned_draft():
    reg = yaml.safe_load(REG.read_text(encoding="utf-8"))
    es = reg["entries"]
    assert len({e["id"] for e in es}) == len(es)
    for e in es:
        assert all(k in e for k in NEED), e["id"]
        assert e["family"] in FAMILIES, e["id"]
        assert e.get("status", "DRAFT") == "DRAFT" and "signed_by" not in e, f"{e['id']}: only the owner signs"
        assert isinstance(e["enabled"], bool)
    assert reg["defaults"]["kill_test"]
