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


def _rss(n, age_h=1.0, link=True, title="ABCD - Outcome of board meeting", sym="ABCD"):
    t = (NOW - timedelta(hours=age_h)).strftime("%a, %d %b %Y %H:%M:%S +0000")
    item = (f"<item><title>{title}</title>" + ("<link>https://nsearchives.nseindia.com/corporate/x.pdf</link>" if link else "")
            + f"<pubDate>{t}</pubDate><symbol>{sym}</symbol><description>d</description></item>")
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
    assert "stock id 0/6" in P.verdict(P.rss_structure(_rss(6, sym=""), NOW))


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
    assert heads and all(u.endswith(".pdf") for u in heads)        # one HEAD per reachable feed
    # the only GETs of a filing are the BSE announcements sample (added after first look, 2026-12-21)
    assert sum(m == "GET" and u.endswith(".pdf") for m, u in p.s.calls) <= P.GET_SAMPLE


# ---- checker tightened after the day-1 review (lead-quant defects 1-6, 2026-12-17) -------------------------------------
def _xml(items):
    return ("<rss><channel>" + "".join(f"<item>{i}</item>" for i in items) + "</channel></rss>").encode()


def _bse_item(code="500325", title="Outcome", age_h=1.0, date_fmt="%d-%b-%Y %H:%M:%S"):
    t = (NOW - timedelta(hours=age_h)).astimezone(P._IST).strftime(date_fmt)
    return (f"<title>{title}</title><scripcode>{code}</scripcode><link>https://www.bseindia.com/x.pdf</link>"
            f"<date>{t}</date>")


def test_an_empty_id_field_is_not_a_stock_id():
    st = P.rss_structure(_xml([_bse_item(code="")] * 6), NOW)
    assert st["with_stock_id"] == 0 and "stock id 0/6" in P.verdict(st)


def test_a_symbol_like_title_is_reported_but_never_passes():
    st = P.rss_structure(_xml([_bse_item(code="", title="NOTICE regarding holiday")] * 6), NOW)
    assert st["title_symbolish"] == 6 and P.verdict(st).startswith("FAIL")


def test_every_item_needs_a_subject():
    st = P.rss_structure(_xml([_bse_item()] * 5 + [_bse_item(title="")]), NOW)
    assert "subject 5/6" in P.verdict(st)


def test_a_future_timestamp_fails_freshness():
    st = P.rss_structure(_xml([_bse_item(age_h=-30)] * 6), NOW)
    assert st["newest_age_h"] == -30.0 and "newest -30.0h" in P.verdict(st)


def test_dates_without_seconds_are_read():
    st = P.rss_structure(_xml([_bse_item(date_fmt="%d-%b-%Y %H:%M")] * 6), NOW)
    assert st["with_time"] == 6 and P.verdict(st) == "PASS (day)"


def test_unparsed_dates_are_named_as_such():
    st = P.rss_structure(_xml([_bse_item().replace("<date>", "<date>sometime ")] * 6), NOW)
    assert st["with_time_field"] == 6 and st["with_time"] == 0
    assert "not parsed by the probe" in P.verdict(st)


def test_a_dtd_is_refused():
    import pytest
    with pytest.raises(ValueError):
        P.rss_structure(b'<!DOCTYPE r [<!ENTITY a "x">]><rss>&a;</rss>', NOW)


def test_nse_json_announcements_use_the_same_marks():
    t = (NOW - timedelta(hours=2)).astimezone(P._IST).strftime("%d-%b-%Y %H:%M:%S")
    row = {"symbol": "ABCD", "desc": "Outcome of Board Meeting", "an_dt": t,
           "attchmntFile": "https://nsearchives.nseindia.com/corporate/a.pdf"}
    assert P.verdict(P.json_structure([row] * 6, NOW)) == "PASS (day)"
    assert "stock id 0/6" in P.verdict(P.json_structure([{**row, "symbol": ""}] * 6, NOW))


def test_www_links_wait_for_the_cookie_warm_up():
    class RS(S):
        def request(self, method, url, **kw):
            self.calls.append((method, url))
            if "RSS/Online" in url:
                body = _rss(6).replace(b"nsearchives.nseindia.com/corporate", b"www.nseindia.com/corporate")
                return R(200, "application/xml", body)
            return R(200, "application/xml", _rss(6))
    p = P.Prober(session=RS({}), sleep=lambda s: None)
    P.run(date(2026, 12, 17), p)
    urls = [u for _m, u in p.s.calls]
    warm = urls.index("https://www.nseindia.com/companies-listing/corporate-filings-actions")
    first_www = min(i for i, u in enumerate(urls) if u.startswith("https://www.nseindia.com"))
    assert first_www == warm
    assert any(m == "HEAD" and "www.nseindia.com/corporate" in u for m, u in p.s.calls)


def test_the_bse_get_check_is_streamed_reads_five_bytes_and_closes():
    class Raw:
        def __init__(self):
            self.asked = []

        def read(self, n):
            self.asked.append(n)
            return b"%PDF-1.7 SECRET BODY"[:n]

    class RR(R):
        def __init__(self):
            super().__init__(200, "application/pdf", b"")
            self.raw, self.closed = Raw(), False

        def close(self):
            self.closed = True

    class GS(S):
        def request(self, method, url, **kw):
            self.calls.append((method, url, kw.get("stream")))
            if url.endswith("announcements.xml"):
                return R(200, "application/rss+xml", _xml([_bse_item() for _ in range(6)]))
            self.last = RR() if method == "GET" and url.endswith(".pdf") else R(200, "application/xml", _xml([]))
            return self.last
    p = P.Prober(session=GS({}), sleep=lambda s: None)
    P.run_announcements(p, now=NOW)
    gets = [c for c in p.s.calls if c[0] == "GET" and c[1].endswith(".pdf")]
    assert len(gets) == P.GET_SAMPLE and all(c[2] is True for c in gets)
    assert p.s.last.closed and p.s.last.raw.asked == [5]
    rows = [r for r in p.rows if r["group"].startswith("announcement links (GET")]
    assert len(rows) == P.GET_SAMPLE and all(r["note"] == "pdf_magic=yes" for r in rows)
    assert "SECRET" not in P.summary_md(date(2026, 12, 21), p.rows)
