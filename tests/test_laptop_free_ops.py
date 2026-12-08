"""BUILD 8 (owner 2026-12-08, laptop independence): ops-health line in the weekly brief, the dividend-feed AMBER,
and the scheduler-health jobs added for every remaining scheduled workflow."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import scan_health as H  # noqa: E402
import scheduler_health as S  # noqa: E402
import weekly_owner_brief as W  # noqa: E402

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


def _fetch_all(age_days: dict):
    """Stub Actions API: every workflow last succeeded `age_days.get(workflow, 0.5)` days before NOW."""
    def fetch(url, headers):
        wf = url.split("/workflows/")[1].split(".yml")[0]
        age = age_days.get(wf, 0.5)
        if age is None:
            return {"workflow_runs": []}
        ts = (NOW - timedelta(days=age)).isoformat().replace("+00:00", "Z")
        return {"workflow_runs": [{"id": 1, "run_started_at": ts}]}
    return fetch


def test_every_scheduled_workflow_has_a_health_job():
    scheduled = set()
    for wf in (ROOT / ".github" / "workflows").glob("cron-*.yml"):
        text = wf.read_text(encoding="utf-8")
        if "schedule:" in text and "cron:" in text:
            scheduled.add(wf.stem)
    covered = {j["workflow"] for j in S.JOBS}
    assert scheduled - covered == set(), f"scheduled workflows with no ops-health job: {scheduled - covered}"


def test_kind_none_uses_the_run_log_only(tmp_path):
    spec = next(j for j in S.JOBS if j["job"] == "kite-refresh")
    assert S._last_fired(tmp_path, spec) is None
    out = S.scheduler_health(tmp_path, NOW, token="t", fetch=_fetch_all({}))
    row = next(r for r in out["jobs"] if r["job"] == "kite-refresh")
    assert row["status"] == "OK" and row["source"] == "run-log"


def test_ops_section_green_when_every_job_inside_cadence(tmp_path):
    lines, owner = W.ops_section(tmp_path, NOW, token="t", fetch=_fetch_all({}))
    assert lines[0].startswith("GREEN ops health") and owner == []
    assert len(lines) == 1 + len(S.JOBS)
    assert all("last success 2026-12-08" in ln or "last success 2026-12-07" in ln for ln in lines[1:])


def test_ops_section_red_when_a_job_missed_its_schedule(tmp_path):
    lines, _ = W.ops_section(tmp_path, NOW, token="t",
                             fetch=_fetch_all({"cron-eod-risk-scan": 6.0, "cron-research-scout": None}))
    assert lines[0].startswith("RED ops health")
    assert "eod-risk-scan OVERDUE" in lines[0] and "research-scout MISSING" in lines[0]


def test_ops_section_is_in_the_brief_and_public(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "ops_section", lambda results: (["GREEN ops health: stub"], []))
    brief = W.build(tmp_path, as_of="2026-12-05")
    ops = next(s for s in brief["sections"] if s["key"] == "ops")
    assert ops["ok"] and ops["lines"] == ["GREEN ops health: stub"]
    assert "GREEN ops health: stub" in W.render_markdown(brief, owner=False)


def test_ops_section_fails_open(tmp_path, monkeypatch):
    def boom(results):
        raise RuntimeError("api down")
    monkeypatch.setattr(W, "ops_section", boom)
    ops = next(s for s in W.build(tmp_path, as_of="2026-12-05")["sections"] if s["key"] == "ops")
    assert not ops["ok"] and "api down" in ops["lines"][0]


def test_dividends_feed_amber_on_failure_missing_and_green_on_success(tmp_path):
    p = tmp_path / "dividends_feed_status.json"
    r = H.check_dividends_feed(p)
    assert r.status == H.AMBER and r.findings[0].key == "dividends-feed:no-status"
    p.write_text(json.dumps({"generated_at": "2026-12-05", "ok": False, "reason": "HTTP 403", "appended": 0}))
    r = H.check_dividends_feed(p)
    assert r.status == H.AMBER and "HTTP 403" in r.findings[0].message
    p.write_text(json.dumps({"generated_at": "2026-12-05", "ok": True, "reason": None, "appended": 8}))
    assert H.check_dividends_feed(p).status == H.GREEN
    assert "dividends-feed" in {n for n, _ in H.CHECKS}


def test_refresh_dividends_writes_status_even_when_the_feed_raises(tmp_path, monkeypatch):
    import run_bhanushali_cron as C

    fake = type(sys)("dividends_feed")

    def refresh(*a, **k):
        raise ConnectionError("refused")
    fake.refresh = refresh
    monkeypatch.setitem(sys.modules, "dividends_feed", fake)
    assert C.refresh_dividends(tmp_path, {"signals": []}, "2026-12-05") is False
    doc = json.loads((tmp_path / "dividends_feed_status.json").read_text(encoding="utf-8"))
    assert doc["ok"] is False and "refused" in doc["reason"]
    assert H.check_dividends_feed(tmp_path / "dividends_feed_status.json").status == H.AMBER


def test_the_scout_runs_on_the_claude_oauth_token_not_the_api_key():
    """Owner 2026-12-08 (B4): the scout authenticates with the CLAUDE_CODE_OAUTH_TOKEN secret, and a missing secret
    fails the job loudly instead of running unauthenticated."""
    wf = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "cron-research-scout.yml").read_text(
        encoding="utf-8")
    assert "claude_code_oauth_token: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}" in wf
    assert "anthropic_api_key" not in wf
    assert "CLAUDE_CODE_OAUTH_TOKEN is not set" in wf
