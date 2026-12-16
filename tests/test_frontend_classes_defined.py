"""Every custom CSS class a frontend component uses is defined in some stylesheet.

2026-12-16 audit: commit 860807d deleted the SignalsV3 stylesheets, which also held the Record-a-fill dialog's classes,
and the dialog rendered unstyled for a month with no failing check. Frontend tests do not run in CI; this one does.
Tailwind utilities, template-built class names and components that no page renders are skipped (named below).
"""
from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "frontend" / "src"

# Components that no page renders (audit 2026-12-16): delete them, then drop them from this list.
NOT_RENDERED = {"components/shared/DisciplineCard.jsx", "components/shared/DecisionBand.jsx",
                "components/shared/Recovery.jsx", "components/layout/Header.jsx"}
# Known gaps still to fix (audit 2026-12-16), so new ones fail while these are tracked.
KNOWN = {"dq-chart-card-body", "dq-chart-card-rail", "num-info", "pv3-eq-period-strip", "nq-aurora-layer",
         "radar-sweep", "t-title-3", "d7-bench-panel", "rec-note", "rec-table"}
TAILWIND = re.compile(
    r"^(p|m|px|py|pt|pb|pl|pr|mx|my|mt|mb|ml|mr|w|h|min|max|text|bg|border|rounded|flex|grid|gap|items|justify|space|"
    r"font|leading|tracking|shadow|opacity|z|top|left|right|bottom|inset|overflow|col|row|order|self|place|ring|outline|"
    r"cursor|select|transition|duration|ease|animate|translate|scale|rotate|fill|stroke|object|aspect|line|whitespace|"
    r"break|sr|not|focus|hover|data|aria|group|peer|size|backdrop|blur|from|to|via|divide|underline|list|align|origin|"
    r"pointer|resize|snap|touch|will|content|decoration|indent|shrink|grow|basis|float|clear|mix|table|accent|appearance|"
    r"columns|box|inline|sm|md|lg|xl|2xl|dark|first|last|disabled|placeholder|caret|scroll|slide|fade|zoom|spin)-")


def _defined() -> set[str]:
    css = " ".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.css"))
    return set(re.findall(r"\.(-?[A-Za-z_][\w-]*)", css))


def _used() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for p in list(SRC.rglob("*.jsx")) + list(SRC.rglob("*.js")):
        rel = p.relative_to(SRC).as_posix()
        if "_internal" in rel or ".test." in rel or rel in NOT_RENDERED:
            continue
        s = p.read_text(encoding="utf-8")
        for m in re.finditer(r'className=(?:"([^"]+)"|\{`([^`]+)`\}|\{\'([^\']+)\'\})', s):
            text = re.sub(r"\$\{[^}]*\}", " ", next(g for g in m.groups() if g))
            for tok in text.split():
                # house classes are kebab-case with a short prefix (ecm-input, pv3-td); "num-" etc. are template stems
                if re.fullmatch(r"[a-z][a-z0-9]*(-[a-z0-9]+)+", tok) and not TAILWIND.match(tok):
                    out.setdefault(tok, set()).add(rel)
    return out


def test_every_rendered_class_has_a_style():
    missing = {k: sorted(v) for k, v in _used().items() if k not in _defined() and k not in KNOWN}
    assert not missing, f"classes used but defined in no stylesheet: {missing}"


def test_the_record_dialog_is_styled():
    defined = _defined()
    dialog = (SRC / "components/shared/ExecutionCaptureModal.jsx").read_text(encoding="utf-8")
    for cls in ("rsm-dialog", "rsm", "rsm-h", "ecm-fields", "ecm-input", "ecm-actions", "ecm-guard", "ecm-warn"):
        assert cls in dialog and cls in defined, cls
