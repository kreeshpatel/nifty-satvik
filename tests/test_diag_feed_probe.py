"""The feed probe is polite (one request per URL, >= 1.1 s apart, stops a host after its first 403) and records
status, content-type and a structural note only."""
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts")]
import diag_feed_probe as P  # noqa: E402


class R:
    def __init__(self, code, ct="text/csv", body=b"a,b\n1,2\n"):
        self.status_code, self.headers, self.content = code, {"Content-Type": ct}, body

    def json(self):
        return {"data": [1, 2]}


class S:
    def __init__(self, codes):
        self.codes, self.calls, self.headers = codes, [], {}

    def request(self, method, url, **kw):
        self.calls.append(url)
        self.keys = getattr(self, "keys", []) + [(method, url, kw.get("data"))]
        host = url.split("/")[2]
        return R(self.codes.get(host, 200))


def test_a_403_stops_that_host_and_every_url_waits():
    sleeps = []
    s = S({"www.nseindia.com": 403})
    rows = P.run(date(2026, 12, 3), P.Prober(session=s, sleep=sleeps.append))
    www = [r for r in rows if r["host"] == "www.nseindia.com"]
    assert www[0]["status"] == 403 and all("skipped" in str(r["status"]) for r in www[1:])
    assert sum("www.nseindia.com" in u for u in s.calls) == 1
    assert len(sleeps) == len(s.calls) and all(x >= 1.0 for x in sleeps)
    assert len(set(s.keys)) == len(s.keys)                        # one request per URL (and POST body)


def test_the_summary_has_no_body_content():
    rows = P.run(date(2026, 12, 3), P.Prober(session=S({}), sleep=lambda x: None))
    md = P.summary_md(date(2026, 12, 3), rows)
    assert "1,2" not in md and "| 200 |" in md


# ---- announcements (swing-desk build step 1) -------------------------------------------------------------------------
from datetime import datetime, timedelta, timezone  # noqa: E402

NOW = datetime(2026, 12, 17, 14, 0, tzinfo=timezone.utc)


def _rss(n, age_h=1.0, link=True, title="ABCD - Outcome of board meeting"):
    t = (NOW - timedelta(hours=age_h)).strftime("%a, %d %b %Y %H:%M:%S +0000")
    item = (f"<item><title>{title}</title>" + ("<link>https://nsearchives.nseindia.com/corporate/x.pdf</link>" if link else "")
            + f"<pubDate>{t}</pubDate><description>d</description></item>")
    return f"<rss><channel>{item * n}</channel></rss>".encode()


def test_rss_structure_counts_fields_without_content():
    st = P.rss_structure(_rss(6), NOW)
    assert st["items"] == 6 and st["with_link"] == st["pdf_links"] == st["with_time"] == st["with_stock_id"] == 6
    assert st["newest_age_h"] == 1.0 and "title" in st["fields"]
    assert P.verdict({k: v for k, v in st.items() if k != "first_link"}) == "PASS (day)"


def test_verdict_applies_every_pre_stated_mark():
    assert "items<5" in P.verdict(P.rss_structure(_rss(3), NOW))
    assert "newest 7.0h" in P.verdict(P.rss_structure(_rss(6, age_h=7), NOW))
    assert "link 0/6" in P.verdict(P.rss_structure(_rss(6, link=False), NOW))
    assert "stock id 0/6" in P.verdict(P.rss_structure(_rss(6, title="outcome of board meeting"), NOW))


def test_announcement_note_carries_no_company_text():
    class RS(S):
        def request(self, method, url, **kw):
            self.calls.append((method, url))
            return R(200, "application/xml", _rss(6, title="SECRETCO - Fraud alleged"))
    p = P.Prober(session=RS({}), sleep=lambda s: None)
    P.run_announcements(p, now=NOW)
    text = P.summary_md(date(2026, 12, 17), p.rows)
    assert "SECRETCO" not in text and "Fraud" not in text and "x.pdf" not in text
    heads = [u for m, u in p.s.calls if m == "HEAD"]
    assert heads and all(u.endswith(".pdf") for u in heads)        # one HEAD per reachable feed, no GET of a filing
    assert sum(m == "GET" and u.endswith(".pdf") for m, u in p.s.calls) == 0
