"""Weekly owner brief (Build track item 7, BUILD 7; owner 2026-12-06). Report-only.

After the Saturday scan, one plain-English page for the owner, under one page:

1. core book instructions (units to buy or sell per fund, tax cost, or "no action");
2. new calls with buy band, stop and the standalone and book-aware shadow sizes (never the shadow grade);
3. refusals and why;
4. corporate-action actions (restated rows, pending exits / RED from the confirm-or-exit shadow);
5. the end-of-day risk scan's RED/AMBER summary;
6. the scorecard and the core-vs-benchmark lines;
7. data-health AMBERs.

Every section is FAIL-OPEN: a missing or unreadable input gives an explicit "data missing" line, never an abort.

Outputs:
* results/weekly_owner_brief.json   - the brief, read by the owner page (`/api/admin/weekly-brief`, admin-gated);
* one GitHub issue "Weekly brief <date>", updated in place on a re-run and closing the previous brief's issue.

The repository is PUBLIC, so the issue carries no owner-only field: the shadow sizes (standalone_size_*, book_size_*)
appear on the admin page only, and the issue says where to read them. No environment variable, token or URL with a
query string is ever written into either output.

    python scripts/weekly_owner_brief.py [--results DIR] [--no-issue]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUT_NAME = "weekly_owner_brief.json"
ISSUE_PREFIX = "Weekly brief"
MISSING = "data missing"
OWNER_ONLY_KEYS = ("standalone_size", "book_size", "shadow_grade", "shadow_p_win")
CA_RECENT_DAYS = 14
FUND_LABEL = {"MOM50": "Midcap150 Momentum 50 (150738)", "MID150": "Midcap 150 (147622)", "ARB": "Arbitrage (119771)"}
_SECRET = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|Bearer\s+[A-Za-z0-9._\-]{10,}|"
                     r"(?i:api[_-]?key|token|secret|password)\s*[=:]\s*\S+|https?://\S+\?\S*=)")


def _load(results: Path, name: str):
    p = results / name
    if not p.exists():
        raise FileNotFoundError(f"results/{name} not found")
    return json.loads(p.read_text(encoding="utf-8"))


def _inr(v) -> str:
    try:
        return f"Rs {round(float(v)):,}"
    except (TypeError, ValueError):
        return "Rs ?"


def _num(v, nd=2) -> str:
    try:
        return f"{float(v):,.{nd}f}"
    except (TypeError, ValueError):
        return "?"


def _section(key: str, title: str, fn, *args) -> dict:
    """Run one section builder; any error becomes an explicit data-missing line (fail-open)."""
    try:
        lines, owner_lines = fn(*args)
        return {"key": key, "title": title, "ok": True, "lines": lines, "owner_lines": owner_lines}
    except Exception as exc:  # noqa: BLE001 - one bad input must never withhold the rest of the brief
        return {"key": key, "title": title, "ok": False,
                "lines": [f"{MISSING}: {type(exc).__name__}: {exc}"], "owner_lines": []}


# ---------------------------------------------------------------------------------------------------- sections
def core_section(results: Path):
    doc = _load(results, "core_paper_book.json")
    ins = doc.get("instructions") or {}
    lines = []
    if doc.get("data_missing"):
        lines.append(f"{MISSING}: NAV for " + ", ".join(map(str, doc["data_missing"])))
    if ins.get("action") == "rebalance":
        lines.append(ins.get("text") or "Rebalance.")
        for s in ins.get("steps") or []:
            lines.append(f"{s.get('side')} {_num(s.get('units'), 3)} units of {FUND_LABEL.get(s.get('fund'), s.get('fund'))}"
                         f" ({_inr(s.get('value'))}); tax cost {_inr(s.get('tax_cost'))}")
    elif ins:
        lines.append("No action. " + (ins.get("text") or ""))
    else:
        lines.append(f"{MISSING}: the core book carries no instruction")
    return lines, []


def _issued_by_id(results: Path) -> dict:
    try:
        return {r.get("id"): r for r in _load(results, "issued_calls.json").get("rows") or []}
    except Exception:  # noqa: BLE001
        return {}


def calls_section(results: Path):
    sig = _load(results, "signals_today_weekly.json")
    fresh = [s for s in sig.get("signals") or [] if s.get("status") == "FRESH"]
    issued = _issued_by_id(results)
    lines, owner = [], []
    if not fresh:
        lines.append(f"No new calls in the {sig.get('generated_at', '?')} scan.")
    for s in sorted(fresh, key=lambda x: x.get("crs_rank") if x.get("crs_rank") is not None else 9):
        t = s.get("ticker")
        what = (f"{t}: {s['buy_note']} " if s.get("buy_only_if_dips") and s.get("buy_note") else
                f"{t}: buy {_num(s.get('buy_zone_low'))}-{_num(s.get('buy_zone_high'))} "
                f"(no chase above {_num(s.get('no_chase_above'))}), stop {_num(s.get('stop'))}, ")
        lines.append(what + f"buy window until {s.get('buy_window_until', '?')}"
                     + (f"; REFUSED at the open: {s['pretrade_refusal']}" if s.get("pretrade_refusal") else ""))
        r = issued.get(f"{t}:{s.get('signal_date')}")
        if r is None:
            owner.append(f"{t}: sizes {MISSING} (no issued-call row yet)")
            continue
        sa = (f"standalone {r['standalone_size_shares']} shares ({_inr(r.get('standalone_size_inr'))}, "
              f"risk {_inr(r.get('standalone_size_risk_inr'))}, cap {r.get('standalone_size_binding_cap')})"
              if r.get("standalone_size_shares") is not None else f"standalone {MISSING}")
        bf = r.get("book_size_fills") or []
        bk = ("; ".join(f"book-aware {b.get('shares')} shares ({_inr(b.get('inr'))}, cap {b.get('binding_cap')}, "
                        f"open heat {_num(b.get('open_heat_pct'), 1)}%)" for b in bf)
              if bf else "book-aware: no fill in the Rs 10L book yet")
        owner.append(f"{t}: {sa}; {bk}")
    return lines, owner


def refusals_section(results: Path):
    lines = []
    got = 0
    for name, label in (("pretrade_refusals.json", "pre-trade"), ("degenerate_stops.json", "degenerate stop")):
        try:
            doc = _load(results, name)
        except Exception as exc:  # noqa: BLE001
            lines.append(f"{label} refusals: {MISSING} ({exc})")
            continue
        got += 1
        for r in doc.get("refused") or []:
            if isinstance(r, dict):
                who = r.get("ticker") or r.get("symbol") or r.get("id") or "?"
                why = r.get("reason") or r.get("why") or r.get("rule") or json.dumps(r, default=str)[:120]
                lines.append(f"{label}: {who} refused - {why}")
            else:
                lines.append(f"{label}: {r}")
        for m in doc.get("missing") or []:
            lines.append(f"{label}: a check failed open ({m}) - {MISSING} for that check")
    if got and not any("refused" in x for x in lines):
        lines.insert(0, "No refusals this week.")
    return lines, []


def ca_section(results: Path, as_of: str):
    lines = []
    cut = (date.fromisoformat(as_of) - timedelta(days=CA_RECENT_DAYS)).isoformat()
    try:
        rows = _load(results, "issued_calls.json").get("rows") or []
        rest = [r for r in rows if r.get("ca_restated")]
        recent = [r for r in rest if any(str(x) >= cut for x in (r["ca_restated"].get("ex_dates") or []))]
        for r in recent:
            ca = r["ca_restated"]
            lines.append(f"{r.get('id')}: restated for {', '.join(ca.get('subjects') or ['a corporate action'])} "
                         f"(ex {', '.join(ca.get('ex_dates') or ['?'])}, factor {ca.get('factor')}); card prices "
                         "now on the post-action basis")
        if not recent:
            lines.append(f"No corporate-action restatement with an ex-date since {cut} ({len(rest)} earlier).")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"restated rows: {MISSING} ({exc})")
    try:
        sh = _load(results, "ca_confirm_shadow.json")
        if sh.get("error"):
            lines.append(f"confirm-or-exit shadow: {MISSING} ({sh['error']})")
        for d in sh.get("decisions") or []:
            red = d.get("red") or d.get("v2final_red")
            if d.get("action") == "exit_pending_ca" or d.get("v2final_action") == "exit_pending_ca" or red:
                lines.append(f"{d.get('symbol')} {d.get('date')}: shadow would exit at {d.get('exit_session') or d.get('v2final_exit_session')}"
                             f" - RED, pending CA confirmation (shadow only; the live hold rule is unchanged)")
        if not any("shadow would exit" in x for x in lines):
            lines.append(f"Confirm-or-exit shadow: no pending exit ({sh.get('held', '?')} held, {sh.get('gaps', 0)} gap(s)).")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"confirm-or-exit shadow: {MISSING} ({exc})")
    return lines, []


def risk_section(results: Path):
    doc = _load(results, "daily_risk_scan.json")
    scans = doc.get("scans") or {}
    if not scans:
        raise ValueError("no scan recorded")
    d = sorted(scans)[-1]
    e = scans[d]
    c = e.get("counts") or {}
    book = e.get("book") or {}
    lines = [f"{d}: {e.get('level')} - RED {c.get('RED', 0)}, AMBER {c.get('AMBER', 0)}, GREEN {c.get('GREEN', 0)}; "
             f"book heat {_num(book.get('heat_pct'), 2)}%"]
    for p in e.get("positions") or []:
        if p.get("level") in ("RED", "AMBER"):
            fl = (p.get("flags") or {})
            why = "; ".join((fl.get("red") or []) + (fl.get("amber") or [])) or "flagged"
            lines.append(f"{p.get('level')} {p.get('ticker')}: {why}")
    bf = book.get("flags") or {}
    for lvl in ("red", "amber"):
        for f in bf.get(lvl) or []:
            lines.append(f"{lvl.upper()} book: {f}")
    return lines, []


def filings_section(results: Path, days: int = 7):
    """Filings reader 7a (swing desk step 3), report-only: RED and AMBER labels of the last ``days`` scan days."""
    doc = _load(results, "filings_reader.json")
    ds = sorted(doc.get("days") or {})
    if not ds:
        raise ValueError("no filings day recorded")
    recent = ds[-days:]
    lines = []
    for d in recent:
        e = doc["days"][d]
        if e.get("data_missing"):
            lines.append(f"{d}: {MISSING} (announcements file unreachable)")
        for x in e.get("labels") or []:
            if x.get("label") in ("RED", "AMBER") and x.get("kind") != "not_classified":
                lines.append(f"{x['label']} {x['symbol']} {x['file_date']}: {x['kind'].replace('_', ' ')} - "
                             f"{x['category']}" + (f" ({x['by']})" if x.get("by") else ""))
        opn = sum(1 for x in e.get("labels") or [] if x.get("kind") == "not_classified")
        if opn:     # one count line, not one AMBER line each: with the model off most open rows are routine
            lines.append(f"{d}: {opn} filing(s) not classified (model off, capped or failed); "
                         "see results/filings_reader.json")
    if not lines:
        lines.append(f"{recent[0]} to {recent[-1]}: no RED or AMBER filing on a held or called name")
    ai = [doc["days"][d].get("ai") or {} for d in recent]
    lines.append(f"model calls {sum(a.get('calls', 0) for a in ai)}, cost ${sum(a.get('usd', 0.0) for a in ai):.4f}"
                 + ("; cap hit" if any(a.get("cap_hit") for a in ai) else ""))
    return lines, []


def scorecard_section(results: Path):
    lines = []
    try:
        sc = _load(results, "weekly_review_scorecard.json")
        fw = sc.get("forward") or {}
        lines.append(f"Swing scorecard: {sc.get('status')} - {sc.get('headline')}")
        lines.append(f"Swing forward: {fw.get('n_closed')} closed, expectancy {fw.get('expectancy_R')}R, win rate "
                     f"{fw.get('win_rate_pct')}%, max drawdown {fw.get('maxdd_pct')}%")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"scorecard: {MISSING} ({exc})")
    try:
        core = _load(results, "core_paper_book.json")
        comp = core.get("comparators") or {}
        if core.get("state") != "RUNNING" or not comp:
            lines.append(f"Core vs benchmark: {MISSING} (core book {core.get('state', '?')})")
        else:
            def last(k):
                v = comp.get(k) or {}
                rows = v.get("rows") or []
                return _num(rows[-1]["index"]) if v.get("available") and rows else MISSING
            lines.append(f"Core vs benchmark since {core.get('start')} (=100): after-tax 60/40 "
                         f"{last('after_tax_60_40_st01')}, Midcap150 Momentum 50 TRI {last('midcap150_momentum50_tri')}; "
                         f"core value {_inr((core.get('mark') or {}).get('value'))}")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"core vs benchmark: {MISSING} ({exc})")
    return lines, []


def health_section(results: Path):
    lines = []
    sh = _load(results, "scan_health.json")
    for c in sh.get("checks") or []:
        if c.get("status") in ("AMBER", "RED"):
            msgs = [f.get("message") for f in (c.get("findings") or []) if f.get("message")]
            lines.append(f"{c.get('status')} {c.get('name')}: " + ("; ".join(msgs[:2]) if msgs else c.get("note") or ""))
    try:
        e = _load(results, "daily_risk_scan.json")
        last = (e.get("scans") or {})[sorted(e.get("scans") or {})[-1]]
        down = [k for k, v in ((last.get("sources") or {}).get("reachable") or {}).items() if v is False]
        if down:
            lines.append("AMBER risk-scan sources unreachable: " + ", ".join(down))
    except Exception:  # noqa: BLE001
        pass
    if not lines:
        lines.append(f"Scan health {sh.get('status')}: no AMBER or RED.")
    return lines, []


def ops_section(results: Path, now_utc=None, token: str | None = None, fetch=None):
    """BUILD 8 (owner 2026-12-08): one ops-health line per scheduled job, from scripts/scheduler_health.py (the
    Actions run log is the firing truth; committed artifacts are the fallback). RED if any job missed its schedule
    (OVERDUE) or has no evidence of a run (MISSING)."""
    import os
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from scheduler_health import scheduler_health

    if token is None:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if not token:
        # without the run log there is no firing truth: artifact times on a fresh checkout are the checkout's own
        raise RuntimeError("no Actions token, so no run-log truth; ops health not judged")
    sh = scheduler_health(results, now_utc, token=token, fetch=fetch)
    bad = [j for j in sh["jobs"] if j["status"] != "OK"]
    head = ("RED ops health: " + ", ".join(f"{j['job']} {j['status']}" for j in bad)) if bad         else f"GREEN ops health: all {len(sh['jobs'])} scheduled jobs inside their cadence"
    lines = [f"{head} (source: {sh['source_of_truth']})"]
    for j in sh["jobs"]:
        last = (j["last_fired_utc"] or "never")[:16].replace("T", " ")
        age = f", {j['age_days']:.1f} d ago" if j["age_days"] is not None else ""
        lines.append(f"{j['status']} {j['job']} ({j['cadence']}): last success {last} UTC{age}")
    return lines, []


def audit_section(results: Path, token: str | None = None, api=None):
    """Open record-audit failures (owner 2026-12-25): the one "Record audit failures <date>" issue that
    scripts/record_audit.py opens when a live-record check fails and closes when a later audit passes. Read from
    GitHub, because the audit writes no file. Report-only."""
    import os
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import record_audit as RA

    if api is None:
        token = token if token is not None else (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "")
        if not token:
            raise RuntimeError("no Actions token, so the open audit issue cannot be read")
        def api(method, path, payload=None):
            return RA._api(method, path, payload, token=token)
    found = RA.open_failure_issues(api)
    if not found:
        # no issue is not proof of a pass: the audit may have stopped, or not finished. Its runs are in Ops health.
        return ["No open record-audit failure issue (whether the audit is running is in the ops-health line "
                "record-audit)"], []
    return [f"AMBER record audit: {i['n_failed']} failing live-record check(s), issue #{i['number']} "
            f"\"{i['title']}\" (report only; closes itself when an audit passes)" for i in found], []


# ---------------------------------------------------------------------------------------------------- assemble
def build(results: Path = RESULTS, as_of: str | None = None) -> dict:
    if as_of is None:
        try:
            as_of = str(_load(results, "signals_today_weekly.json").get("generated_at"))[:10]
        except Exception:  # noqa: BLE001
            as_of = date.today().isoformat()
    sections = [
        _section("core", "Core book", core_section, results),
        _section("calls", "New calls", calls_section, results),
        _section("refusals", "Refusals", refusals_section, results),
        _section("ca", "Corporate actions", ca_section, results, as_of),
        _section("risk", "End-of-day risk scan", risk_section, results),
        _section("filings", "Filings (held and called names, report-only)", filings_section, results),
        _section("scorecard", "Scorecard and core vs benchmark", scorecard_section, results),
        _section("health", "Data health", health_section, results),
        _section("ops", "Ops health (scheduled jobs)", ops_section, results),
        _section("audit", "Record audit (live-record checks)", audit_section, results),
    ]
    brief = {"schema_version": 1, "as_of": as_of, "title": f"{ISSUE_PREFIX} {as_of}", "mode": "report-only",
             "sections": sections}
    _assert_clean(brief)
    return brief


def _assert_clean(brief: dict) -> None:
    text = json.dumps(brief, default=str)
    if _SECRET.search(text):
        raise ValueError("the brief matched a secret pattern; refusing to publish it")
    if "shadow_grade" in text:
        raise ValueError("the brief must not carry the shadow grade")


def render_markdown(brief: dict, *, owner: bool) -> str:
    """The brief as markdown. owner=False (the public issue) leaves out every owner-only line."""
    out = [f"# {brief['title']}", "", "Report-only. Nothing here places an order or changes the book.", ""]
    for s in brief["sections"]:
        out.append(f"## {s['title']}")
        out += [f"- {x}" for x in s["lines"]]
        if s.get("owner_lines"):
            if owner:
                out += [f"- {x}" for x in s["owner_lines"]]
            else:
                out.append("- Shadow sizes (standalone and book-aware): on the owner page, Admin > Weekly brief.")
        out.append("")
    md = "\n".join(out).rstrip() + "\n"
    if not owner and any(k in md for k in OWNER_ONLY_KEYS):
        raise ValueError("an owner-only field reached the public issue body")
    if _SECRET.search(md):
        raise ValueError("the issue body matched a secret pattern; refusing to publish it")
    return md


def sync_issue(brief: dict, gh=None) -> str:
    """One open 'Weekly brief <date>' issue: updated in place on a re-run; any earlier open brief is closed.
    gh(args) -> stdout runs the GitHub CLI (injectable for tests)."""
    gh = gh or (lambda args: subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout)
    title = brief["title"]
    body = render_markdown(brief, owner=False)
    found = json.loads(gh(["issue", "list", "--state", "open", "--search", f'"{ISSUE_PREFIX}" in:title',
                           "--json", "number,title", "--limit", "20"]) or "[]")
    found = [i for i in found if str(i.get("title", "")).startswith(ISSUE_PREFIX)]
    same = [i for i in found if i.get("title") == title]
    did = []
    if same:
        gh(["issue", "edit", str(same[0]["number"]), "--body", body])
        did.append(f"updated #{same[0]['number']}")
    else:
        gh(["issue", "create", "--title", title, "--body", body])
        did.append("opened")
    for i in found:
        if i.get("title") != title:
            gh(["issue", "close", str(i["number"]), "--comment", f"Superseded by {title}."])
            did.append(f"closed #{i['number']}")
    return ", ".join(did)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Weekly owner brief (report-only)")
    ap.add_argument("--results", default=str(RESULTS))
    ap.add_argument("--no-issue", action="store_true")
    a = ap.parse_args(argv)
    results = Path(a.results)
    brief = build(results)
    (results / OUT_NAME).write_text(json.dumps(brief, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(render_markdown(brief, owner=False))
    if not a.no_issue:
        try:
            print("issue:", sync_issue(brief))
        except Exception as exc:  # noqa: BLE001 - the brief file is written; the issue is best-effort
            print(f"::warning::weekly brief issue not synced ({type(exc).__name__})", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
