#!/usr/bin/env python3
"""Generate the PRODUCT wiring map: every value the weekly book publishes, and who reads it.

WHY THIS EXISTS. `skills/repo-map` maps the ENGINE's values -- the frozen cfg, the sizing
kernel, the exit decision -- and it is the reason those cannot drift silently. Nothing mapped
the other half: the path from a field in `results/signals_today_weekly.json`, through the API
routers, to the React page that prints it. Every defect found on 2026-08-28 lived on that path
and none of them was a reasoning error:

  * `buy_zone_low/high` was published for weeks and read by nobody, while both pages printed
    `entry_low/high` -- the signal WEEK's candle, whose low IS the stop. The board told the
    reader to buy at the stop, and the two pages disagreed with each other.
  * `filled_today` was read as "did this signal trigger", which it never meant.
  * `ext_pct_over_sma44`, `crs_rank`, `no_chase_above`, `band_width_pct` and `body_ratio` --
    the model's entire stated rationale -- were produced every week and displayed nowhere.

A field that is produced and never read is not free: it is a decision the model made and the
product silently withheld. A field read from the wrong source is worse. This map makes both
visible as a diff.

WHAT IT IS NOT. It proves REFERENCE, not correctness: it can tell you `entry_low` is read by
ThisWeek.jsx, not whether that is the right field to read. Judgement stays with the reader --
the map's job is to make the question askable at a glance instead of requiring a grep.

Stdlib only, fully sorted, deterministic -- same contract as scripts/gen_depgraph.py, so the
generated doc diffs cleanly and a re-run is a no-op.

    regenerate with: python scripts/gen_wiring_map.py
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "PRODUCT_WIRING.md"

# The published artifacts are READ from the newest dated frozen copy under tests/fixtures, not from
# results/. Scheduled bots rewrite results/ on main without running CI; when the map read them, a bot
# commit that added a field made the committed map stale and turned main red with no code change
# (2026-12-21, fixed by #317). Reading a dated copy makes the map a function of code plus a dated
# snapshot: it moves only when someone refreshes the snapshot, in a reviewed PR. The cost: a field a
# bot starts publishing shows up here at the next refresh, not on the day it appears.
DATA_ROOT = sorted((ROOT / "tests" / "fixtures").glob("frozen_*"))[-1]
if os.environ.get("NQ_RECORD_AUDIT"):      # the record audit asks whether the map still matches the LIVE files
    DATA_ROOT = ROOT

# Producers: the committed artifacts the live weekly book writes.
PRODUCERS: dict[str, str] = {
    "results/signals_today_weekly.json": "weekly scanner (Saturday)",
    "results/weekly_monitor.json": "daily monitor (weekdays 16:15 IST)",
}

# Consumers, in the order a value travels. Label -> path relative to ROOT.
# `cards lib` holds the pure derivations that were extracted OUT of the pages on
# 2026-08-28 precisely because inline expressions are how four of them went wrong
# unnoticed. It reads field names too, so it belongs on the path.
CONSUMERS: list[tuple[str, str]] = [
    ("api", "dashboard/backend/routers/signals.py"),
    ("api-exec", "dashboard/backend/routers/execution.py"),
    ("recon", "dashboard/backend/services/reconciliation.py"),
    ("cards lib", "frontend/src/lib/cards.js"),
    # The issued-calls record reads held cards' `ca_hold` into corporate_action_pending (Research page).
    ("issued calls", "scripts/issued_calls.py"),
    ("This week", "frontend/src/pages/ThisWeek.jsx"),
    # Routed pages after the v7 redesign (PR #179, see frontend/src/App.js). The old names (SignalsV3,
    # DashboardV3, RecommendationHistory) no longer exist, so scanning them silently read nothing.
    ("Research", "frontend/src/pages/ResearchV7.jsx"),
    ("Dashboard", "frontend/src/pages/DashboardV5.jsx"),
    ("Portfolio", "frontend/src/pages/PortfolioV7.jsx"),
    ("Paper book", "frontend/src/pages/PortfolioV3.jsx"),
    ("Stock", "frontend/src/pages/StockV7.jsx"),
    ("History", "frontend/src/pages/TrackRecordV7.jsx"),
]

# Pairs that are easy to read for one another. The map calls these out explicitly because
# picking the wrong one of a pair is a silent defect: both exist, both are numbers, both look
# plausible on a card. Each entry is (preferred, confusable_with, why).
# A hazard row is only useful if it points somewhere specific: `entry` vs `fill_price` was
# tried here and flagged seven consumers, because `entry` is legitimately read everywhere. A
# row that indicts the whole codebase teaches nothing, so pairs go here only when the wrong
# choice is both plausible AND localised.
ALIAS_HAZARDS: list[tuple[str, str, str]] = [
    ("buy_zone_low", "entry_low",
     "entry_low is the signal WEEK's candle low, which IS the stop. The record buys inside "
     "buy_zone_*, never down to the stop."),
    ("buy_zone_high", "entry_high",
     "entry_high happens to equal buy_zone_high on most cards, which is exactly why reading the "
     "wrong one goes unnoticed until a card where it does not."),
    ("window_filled", "filled_today",
     "filled_today is recomputed against the LAST bar every run and means 'can I buy at today's "
     "open'. window_filled is whether the signal ever triggered."),
]

# Fields published on purpose that NO surface reads, each with the reason it stays that way.
#
# This is the difference between a report and a gate. The unread list started as something you
# could scroll past; with this registry the doc splits it in two, and a test asserts the
# UNDECLARED half is empty. A new field the scanner or monitor starts publishing then fails CI
# until somebody either wires it or writes down why not — which is the only way a list like this
# stays at zero instead of quietly growing.
#
# "Engine-internal" is a legitimate answer. "Nobody looked" is not, and is what this prevents.
INTENTIONALLY_UNREAD: dict[str, str] = {
    "band_is_wide":
        "Shown by the deleted SignalsV3 page as an informational chip or row; the v7 redesign (PR #179) dropped it. On 2026-11-13 the owner restored only the trade-management fields (stop hit, +2R reached, next exit, fill, distance to stop, buy window, no-chase ceiling) to This Week. This one stays unread pending the owner's product call.",
    "band_width_pct":
        "Shown by the deleted SignalsV3 page as an informational chip or row; the v7 redesign (PR #179) dropped it. On 2026-11-13 the owner restored only the trade-management fields (stop hit, +2R reached, next exit, fill, distance to stop, buy window, no-chase ceiling) to This Week. This one stays unread pending the owner's product call.",
    "body_ratio":
        "Shown by the deleted SignalsV3 page as an informational chip or row; the v7 redesign (PR #179) dropped it. On 2026-11-13 the owner restored only the trade-management fields (stop hit, +2R reached, next exit, fill, distance to stop, buy window, no-chase ceiling) to This Week. This one stays unread pending the owner's product call.",
    "ext_cap_pct":
        "Shown by the deleted SignalsV3 page as an informational chip or row; the v7 redesign (PR #179) dropped it. On 2026-11-13 the owner restored only the trade-management fields (stop hit, +2R reached, next exit, fill, distance to stop, buy window, no-chase ceiling) to This Week. This one stays unread pending the owner's product call.",
    "ext_pct_over_sma44":
        "Shown by the deleted SignalsV3 page as an informational chip or row; the v7 redesign (PR #179) dropped it. On 2026-11-13 the owner restored only the trade-management fields (stop hit, +2R reached, next exit, fill, distance to stop, buy window, no-chase ceiling) to This Week. This one stays unread pending the owner's product call.",
    "record_would_skip_as_extended":
        "Shown by the deleted SignalsV3 page as an informational chip or row; the v7 redesign (PR #179) dropped it. On 2026-11-13 the owner restored only the trade-management fields (stop hit, +2R reached, next exit, fill, distance to stop, buy window, no-chase ceiling) to This Week. This one stays unread pending the owner's product call.",
    "stop_week_low":
        "Shown by the deleted SignalsV3 page as an informational chip or row; the v7 redesign (PR #179) dropped it. On 2026-11-13 the owner restored only the trade-management fields (stop hit, +2R reached, next exit, fill, distance to stop, buy window, no-chase ceiling) to This Week. This one stays unread pending the owner's product call.",
    "frozen_price":
        "Shown by the deleted SignalsV3 page as an informational chip or row; the v7 redesign (PR #179) dropped it. On 2026-11-13 the owner restored only the trade-management fields (stop hit, +2R reached, next exit, fill, distance to stop, buy window, no-chase ceiling) to This Week. This one stays unread pending the owner's product call.",
    "plan_tags":
        "A second, LOSSIER phrasing of `exit_plan.tranches[].do`, which CasePanel already prints "
        "verbatim. The tag reads 'Hold 20% runner to the 44w-SMA 897.65'; the `do` reads 'Exit "
        "only on a weekly CLOSE below the 44-week SMA'. Dropping the weekly-close condition "
        "changes the rule from a close to a touch. Two phrasings of one instruction, and only "
        "one of them was backtested.",
    "implied_trail_sma20":
        "The producer marks it NOT an active level — the ratchet trail only moves at the weekly "
        "close. Showing a level the engine will not act on until Saturday invites acting on it.",
    "sma20":
        "Raw input to implied_trail_sma20 above; carries no instruction of its own.",
    "today_open":
        "Engine input to window_filled. The reader-facing fact it supports — 'Filled Mon, 24 Aug "
        "at 1,298.00' — is already on the row, priced and dated.",
    "window_basis":
        "Provenance for `buy_window_open`, added with B-4 (2026-09-28): the date the window was "
        "compared against, the feed's own as-of, and whether the feed is behind. Deliberately not a "
        "surface field — a reader does not act on it, and printing a second date beside the window "
        "invites reading the FEED's date as the window's. It exists so that a window reading 'open' "
        "against today while the data is days stale is diagnosable from the artifact rather than "
        "from the operator's memory, which is the failure B-4 fixed.",
}

# Fields that carry a calendar DATE with no time and no zone. `new Date('YYYY-MM-DD')` is UTC
# midnight, so formatting one in a timezone behind UTC renders the previous day.
DATE_FIELDS = {
    "signal_date", "bought_date", "buy_window_until", "close_date", "due_date",
    "filled_on", "as_of", "generated_at",
}

IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def envelope_fields() -> dict[str, dict[str, set[str]]]:
    """{producer: {field: {card shapes it appears on}}} from the committed artifacts."""
    out: dict[str, dict[str, set[str]]] = {}
    for rel in PRODUCERS:
        path = DATA_ROOT / rel
        if not path.exists():
            continue
        try:
            blob = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        fields: dict[str, set[str]] = {}
        records: list[tuple[str, dict]] = []
        # The CURRENT envelope plus every archived snapshot of it.
        #
        # Reading only the current file made the `card statuses` column describe THIS WEEK's card
        # mix, so the committed map churned whenever the mix changed and the test went red on a
        # cron commit that had changed no code. A week with no stopped-out name dropped `HIT_STOP`
        # from nineteen rows at once — a diff that looks like a wiring change and is not one.
        #
        # The union over the archive is monotonic: a status that has ever been observed stays
        # listed, so an absent status is silent and a genuinely NEW one still shows up as a real
        # diff. That is the signal the column is for.
        for b in [blob, *_archived(rel)]:
            if not isinstance(b, dict):
                continue
            for key in ("signals", "monitors", "missed_exits"):
                for rec in b.get(key) or []:
                    if isinstance(rec, dict):
                        shape = str(rec.get("status") or rec.get("kind") or key)
                        records.append((shape, rec))
        for shape, rec in records:
            for f in rec:
                fields.setdefault(f, set()).add(shape)
        if fields:
            out[rel] = fields
    return out


def _archived(rel: str) -> list[dict]:
    """Every committed archive snapshot of the producer at `rel`, oldest first.

    Sorted so the generator is deterministic regardless of filesystem order — the map is committed
    and diffed, so a stable byte-for-byte output is the whole contract.
    """
    out: list[dict] = []
    for snap in sorted((DATA_ROOT / "results" / "archive").glob(f"*/{Path(rel).name}")):
        try:
            out.append(json.loads(snap.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            continue
    return out


def consumer_tokens() -> dict[str, set[str]]:
    """{consumer label: every identifier that appears in its source}."""
    seen: dict[str, set[str]] = {}
    for label, rel in CONSUMERS:
        path = ROOT / rel
        # A renamed or deleted page must fail here, not read as "consumes nothing": the v7 redesign
        # (PR #179) deleted three listed pages and the map silently reported their fields as unread.
        if not path.exists():
            raise FileNotFoundError(f"wiring-map consumer '{label}' is missing: {rel}. Update CONSUMERS.")
        seen[label] = set(IDENT.findall(path.read_text(encoding="utf-8", errors="ignore")))
    return seen


def render() -> str:
    produced = envelope_fields()
    tokens = consumer_tokens()
    labels = [label for label, _ in CONSUMERS]

    lines: list[str] = [
        "# Product wiring map — what the book publishes, and who reads it",
        "",
        "**Generated — do not edit by hand.** `python scripts/gen_wiring_map.py`",
        "",
        "This is the product-surface twin of [`skills/repo-map`](../skills/repo-map/SKILL.md),",
        "which maps the engine's values. This one maps the path a value travels from the weekly",
        "artifacts, through the API, to the page that prints it.",
        "",
        "It proves REFERENCE, not correctness: a tick means the file mentions the field, not that",
        "it uses the right one. Read the hazards section for the pairs where that distinction has",
        "already cost us.",
        "",
        "A field with no consumer is a decision the model made and the product withheld. That is",
        "not automatically a bug — some fields are engine-internal — but each one should be a",
        "choice somebody made, not an oversight nobody noticed.",
        "",
    ]

    for rel, fields in sorted(produced.items()):
        lines += [
            f"## `{rel}`",
            "",
            f"Written by the {PRODUCERS[rel]}.",
            "",
            "| field | on cards | " + " | ".join(labels) + " | read by |",
            "|---|---|" + "---|" * (len(labels) + 1),
        ]
        unread: list[str] = []
        for field in sorted(fields):
            marks = ["✓" if field in tokens[label] else "·" for label in labels]
            n = sum(1 for m in marks if m == "✓")
            if n == 0:
                unread.append(field)
            shapes = ",".join(sorted(fields[field]))
            lines.append(f"| `{field}` | {shapes} | " + " | ".join(marks) + f" | **{n}** |")
        lines.append("")
        declared = [f for f in unread if f in INTENTIONALLY_UNREAD]
        undeclared = [f for f in unread if f not in INTENTIONALLY_UNREAD]
        if declared:
            lines += [f"**Unread by decision ({len(declared)})**", ""]
            for f in declared:
                lines.append(f"- `{f}` — {INTENTIONALLY_UNREAD[f]}")
            lines.append("")
        if undeclared:
            lines += [
                f"**Unread and UNDECLARED ({len(undeclared)}):** "
                + ", ".join(f"`{f}`" for f in undeclared) + ".",
                "",
                "Each is a value the model computed and no surface shows, with no reason on",
                "record. Wire it, or add it to `INTENTIONALLY_UNREAD` in the generator with the",
                "reason. `tests/test_wiring_map.py` fails while this list is non-empty.",
                "",
            ]

    lines += ["## Alias hazards", "",
              "Pairs where both fields exist, both are plausible, and picking the wrong one is",
              "silent. Every one of these has been read wrongly at least once.", "",
              "| prefer | easily confused with | why it matters | wrong one still referenced by |",
              "|---|---|---|---|"]
    for prefer, confusable, why in ALIAS_HAZARDS:
        users = [label for label in labels if confusable in tokens[label]]
        lines.append(f"| `{prefer}` | `{confusable}` | {why} | "
                     + (", ".join(users) if users else "— none") + " |")

    lines += ["", "## Calendar-date fields", "",
              "These carry a day with no time and no zone. In JavaScript, `new Date('2026-08-28')`",
              "is UTC midnight, so formatting it in a timezone behind UTC renders the previous day.",
              "Parse them as LOCAL dates (`parseCalendarDate` in SignalsV3.jsx), never with a bare",
              "`new Date(str)`.", "",
              "| field | referenced by |", "|---|---|"]
    all_fields = {f for fields in produced.values() for f in fields}
    for field in sorted(DATE_FIELDS & all_fields):
        users = [label for label in labels if field in tokens[label]]
        lines.append(f"| `{field}` | " + (", ".join(users) if users else "— none") + " |")

    lines += ["", "## How to use this", "",
              "1. Adding a field to the weekly envelope? Regenerate and check it has a consumer.",
              "2. Reading a field on a page? Check the hazards table first — the plausible name",
              "   is not always the right one.",
              "3. Reviewing a surface that 'looks thin'? Scan the unread lists. That is the",
              "   model's own reasoning, already computed, sitting unused.",
              "4. Publishing a NEW field? It lands in 'unread and undeclared' and fails the test",
              "   until it is wired or declared. That is deliberate — the alternative is a list",
              "   that grows quietly.",
              ""]
    return "\n".join(lines)


def undeclared_unread() -> dict[str, list[str]]:
    """{producer: [field, ...]} published by that producer, read by nothing, and not declared.

    Exported so the test asserts against the SAME join the doc renders, rather than a second
    implementation of it that could agree while both are wrong.
    """
    tokens = consumer_tokens()
    out: dict[str, list[str]] = {}
    for rel, fields in sorted(envelope_fields().items()):
        missing = sorted(
            f for f in fields
            if f not in INTENTIONALLY_UNREAD
            and not any(f in tokens[label] for label, _ in CONSUMERS)
        )
        if missing:
            out[rel] = missing
    return out


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
