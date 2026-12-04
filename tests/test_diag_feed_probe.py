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
