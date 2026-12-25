"""Filings reader 7b (swing desk step 7b): report-only, links and labels only, isolated from the engine.

Hermetic: every PDF here is synthetic, written by the test (no company text is committed), and nothing touches the
network. The extraction tests need pypdf, which is installed only in the 7b workflow step; they skip elsewhere.
"""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
import filings_docs as D  # noqa: E402

METHOD = ROOT / "diagnostics" / "research" / "2026-12_filings_docs_7b_METHOD.md"


def _pdf(text: str) -> bytes:
    """A minimal one-page PDF whose page shows `text` (one line per Tj), with a correct xref table."""
    lines = text.split("\n")
    ops = "BT /F1 10 Tf 40 750 Td 12 TL " + " ".join(
        "(" + ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T*" for ln in lines) + " ET"
    stream = ops.encode("latin-1")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


def _item(code="500001", title="ACME LTD - 500001 - Announcement under Regulation 30 (LODR)-Updates",
          desc="General update", link="https://www.bseindia.com/xml-data/corpfiling/AttachLive/a1.pdf"):
    return {"scripcode": code, "title": title, "description": desc, "link": link, "time": "24 Dec 2026 10:00:00"}


ID = {"ACME": {"isin": "INE000A01011", "scripcode": "500001"}}


def _fake_extract(text):
    return lambda pdf: {"pages": 1, "text": text}


def _run(items, *, fetch=None, extract=None, seen=None, names=frozenset({"ACME"}), id_map=ID, clock=None):
    fetch = fetch or (lambda u: ("fetched", b"%PDF-1.4 x"))
    kw = {"fetch": fetch, "extract": extract or _fake_extract("General update.")}
    if clock:
        kw["clock"] = clock
    return D.run("2026-12-24", items, id_map, set(names), dict(seen or {}), **kw)


# ---- labels ---------------------------------------------------------------------------------------------------------
def test_a_red_phrase_only_in_the_document_is_raised_above_the_headline():
    e, _ = _run([_item()], extract=_fake_extract("Intimation.\nThe lender has invoked the pledge\non promoter shares."))
    d = e["docs"][0]
    assert (d["headline_label"], d["doc_label"], d["doc_kind"]) == (None, "RED", "pledge_invoked")
    assert e["cross"] == {"raised": 1, "lowered": 0, "unchanged": 0, "unread": 0}


def test_a_phrase_split_across_pdf_lines_still_matches():
    _, kind = D.label_document("credit rating\nrevised to\n'D' by the agency")
    assert kind == "default_or_d_rating"


def test_a_negated_statement_in_the_document_stays_open():
    lab, _ = D.label_document("We confirm there is no invocation of pledge on promoter shares.")
    assert lab is None


def test_an_ordinary_filing_reads_other_or_open_never_red():
    e, _ = _run([_item(desc="Newspaper publication")], extract=_fake_extract("Copy of newspaper advertisement."))
    assert e["docs"][0]["doc_label"] in ("OTHER", None)


def test_a_scanned_pdf_with_no_text_reads_amber_document_unread():
    e, _ = _run([_item()], extract=_fake_extract("   \n  "))
    d = e["docs"][0]
    assert (d["doc_label"], d["doc_kind"], d["status"]) == ("AMBER", "document_unread", "unread_no_text")
    assert e["cross"]["unread"] == 1


@pytest.mark.parametrize("status", ["unread_too_large", "unread_not_pdf", "unread_timeout", "unread_http_403"])
def test_a_failed_download_reads_amber_document_unread(status):
    e, _ = _run([_item()], fetch=lambda u: (status, None))
    d = e["docs"][0]
    assert (d["doc_label"], d["doc_kind"], d["status"]) == ("AMBER", "document_unread", status)


def test_no_parser_is_a_recorded_state_not_a_crash():
    e, _ = _run([_item()], extract=lambda pdf: {"error": "no_parser"})
    assert e["docs"][0]["status"] == "unread_no_parser"


# ---- matching, links, caps, dedupe ----------------------------------------------------------------------------------
def test_only_identifier_matches_are_read_and_unplaced_names_are_listed():
    other = _item(code="599999", title="ACME LTD - 599999 - update")       # same name in the title, other scrip code
    e, _ = _run([_item(), other], names={"ACME", "NOID"})
    assert [d["scripcode"] for d in e["docs"]] == ["500001"]
    assert "NOID: no BSE id" in e["data_missing"]


def test_the_id_map_joins_on_isin_only():
    isin = {"ACME": "INE000A01011", "ZED": "INE999Z01019"}
    codes = {"INE000A01011": "500001"}
    assert D.build_id_map({"ACME", "ZED"}, isin, codes) == ID


def test_a_link_off_the_exchange_host_is_never_fetched():
    called = []
    bad = [_item(link="https://evil.example.com/x.pdf"), _item(link="http://www.bseindia.com/x.pdf"),
           _item(link="https://bseindia.com.evil.example/x.pdf")]
    e, _ = _run(bad, fetch=lambda u: called.append(u) or ("fetched", b"%PDF-"))
    assert called == [] and e["counts"]["skipped_link"] == 3 and len(e["not_read_ids"]["skipped_link"]) == 3


def test_a_document_read_before_is_not_read_again():
    e1, seen = _run([_item()])
    e2, _ = _run([_item()], seen=seen)
    assert len(e1["docs"]) == 1 and e2["docs"] == [] and e2["counts"]["skipped_seen"] == 1


def test_at_most_fifteen_documents_a_run_and_the_rest_are_counted_as_left():
    items = [_item(link=f"https://www.bseindia.com/a{i}.pdf") for i in range(20)]
    e, seen = _run(items)
    assert len(e["docs"]) == D.MAX_DOCS == 15 and e["caps_hit"]["docs"] and len(seen) == 15
    assert e["counts"]["left_at_cap"] == 5
    left = e["not_read_ids"]["left_at_cap"]
    assert len(left) == 5 and all(re.fullmatch(r"[0-9a-f]{16}", x) for x in left) and not set(left) & set(seen)


def test_the_budget_counts_from_the_start_of_the_step():
    """main() passes the step's start: time spent on the identifier files and the feed counts against 3 minutes."""
    e, _ = D.run("2026-12-24", [_item()], ID, {"ACME"}, {}, fetch=lambda u: ("fetched", b"%PDF-"),
                 extract=_fake_extract("x y z"), clock=lambda: 1000.0, t0=1000.0 - D.STEP_BUDGET_S - 1)
    assert e["caps_hit"]["budget"] and e["docs"] == [] and e["counts"]["left_at_cap"] == 1


def test_the_identifier_files_stop_at_their_deadline():
    sess = _Sess(_Resp(404, []))
    nse, bse, note = D.fetch_id_files(sess, "2026-12-24", deadline=0.0, clock=lambda: 1.0)
    assert (nse, bse) == (None, None) and sess.urls == [] and "budget used" in note


def test_the_step_budget_stops_the_run():
    t = iter(range(0, 10_000, 100))
    e, _ = _run([_item(link=f"https://www.bseindia.com/a{i}.pdf") for i in range(5)], clock=lambda: next(t))
    assert e["caps_hit"]["budget"] and len(e["docs"]) < 5


def test_name_coverage_is_reported_beside_p1():
    e, _ = _run([_item()], names={"ACME", "NOID"})
    assert e["names"] == {"watched": 2, "with_bse_id": 1}


def test_the_bhavcopy_parsers_read_the_udiff_columns():
    nse = b"TradDt,TckrSymb,SctySrs,ISIN\n2026-12-23,ACME,EQ,INE000A01011\n2026-12-23,ACMEX,N1,INE000A08888\n"
    bse = b"\xef\xbb\xbfTradDt,FinInstrmId,TckrSymb,ISIN\n2026-12-23,500001,ACME,INE000A01011\n"
    assert D.nse_isins(nse) == {"ACME": "INE000A01011"}
    assert D.bse_codes(bse.removeprefix(b"\xef\xbb\xbf")) == {"INE000A01011": "500001"}


def test_a_bom_on_the_bse_bhavcopy_is_accepted():
    body = b"\xef\xbb\xbfTradDt,FinInstrmId,TckrSymb,ISIN\n2026-12-23,500001,ACME,INE000A01011\n"
    class R:
        def __init__(self, url):
            self.status_code, self.content = (200, body) if "bseindia" in url else (404, b"")
    sess = _Sess(R)
    _nse, bse, _ = D.fetch_id_files(sess, "2026-12-24", lookback=1)
    assert bse is not None and bse.startswith(b"TradDt")


def test_a_utf16_feed_is_refused():
    with pytest.raises(ValueError):
        D.parse_feed('<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE x [<!ENTITY a "b">]><rss/>'.encode("utf-16"))


def test_an_unreachable_feed_writes_one_data_missing_line():
    e, _ = _run(None)
    assert e["docs"] == [] and any("feed unreachable" in x for x in e["data_missing"])


def test_the_feed_parser_refuses_entities_and_reads_items():
    with pytest.raises(ValueError):
        D.parse_feed(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss></rss>')
    xml = (b"<rss><channel><item><title>T</title><description>S</description><link>https://www.bseindia.com/a.pdf"
           b"</link><pubDate>24 Dec 2026</pubDate><scripcode>500001</scripcode></item></channel></rss>")
    assert D.parse_feed(xml) == [{"scripcode": "500001", "title": "T", "description": "S",
                                  "link": "https://www.bseindia.com/a.pdf", "time": "24 Dec 2026"}]


class _Resp:
    def __init__(self, status, chunks, headers=None):
        self.status_code, self._c, self.headers = status, chunks, headers or {}

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def iter_content(self, n):
        yield from self._c


class _Sess:
    def __init__(self, resp):
        self.resp, self.kw, self.urls = resp, None, []

    def get(self, url, **kw):
        self.kw = kw
        self.urls.append(url)
        return self.resp(url) if callable(self.resp) else self.resp


def test_the_download_is_streamed_capped_and_checked_for_a_pdf_signature():
    big = _Sess(_Resp(200, [b"%PDF-" + b"0" * (1 << 20)] * 6))
    u = "https://www.bseindia.com/a.pdf"
    assert D.fetch_pdf(big, u) == ("unread_too_large", None) and big.kw["stream"] is True
    assert big.kw["allow_redirects"] is False
    assert D.fetch_pdf(_Sess(_Resp(200, [b"<html>"])), u) == ("unread_not_pdf", None)
    assert D.fetch_pdf(_Sess(_Resp(406, [])), u) == ("unread_http_406", None)
    assert D.fetch_pdf(_Sess(_Resp(200, [b"%PDF-1.4 ok"])), u) == ("fetched", b"%PDF-1.4 ok")


@pytest.mark.parametrize("target", ["https://evil.example.com/x.pdf", "http://www.bseindia.com/x.pdf",
                                    "https://169.254.169.254/latest"])
def test_a_redirect_off_the_exchange_host_is_never_followed(target):
    sess = _Sess(lambda url: _Resp(302, [], {"Location": target}) if "bseindia" in url and url.startswith("https")
                 else _Resp(200, [b"%PDF-1.4 secret"]))
    assert D.fetch_pdf(sess, "https://www.bseindia.com/a.pdf") == ("unread_offhost_redirect", None)
    assert sess.urls == ["https://www.bseindia.com/a.pdf"]          # the off-host address was never requested


def test_a_redirect_within_the_exchange_host_is_followed():
    sess = _Sess(lambda url: _Resp(302, [], {"Location": "/b.pdf"}) if url.endswith("/a.pdf")
                 else _Resp(200, [b"%PDF-1.4 ok"]))
    assert D.fetch_pdf(sess, "https://www.bseindia.com/a.pdf") == ("fetched", b"%PDF-1.4 ok")


def test_a_redirect_loop_stops():
    sess = _Sess(lambda url: _Resp(302, [], {"Location": url}))
    assert D.fetch_pdf(sess, "https://www.bseindia.com/a.pdf") == ("unread_too_many_redirects", None)


# ---- storage: links and labels only ---------------------------------------------------------------------------------
SECRET = "Zyxwvut Quorble invoked the pledge on promoter shares"


def test_no_company_text_is_written(tmp_path):
    item = _item(title="QUORBLE LTD - 500001 - Zyxwvut notice", desc="Zyxwvut Quorble headline")
    e, seen = _run([item], extract=_fake_extract(SECRET))
    out, sp = tmp_path / "docs.json", tmp_path / "seen.json"
    D.write(e, seen, ID, "note", out=out, seen_path=sp)
    blob = out.read_text(encoding="utf-8") + sp.read_text(encoding="utf-8")
    for word in ("Zyxwvut", "Quorble", "QUORBLE", "promoter shares"):
        assert word not in blob
    doc = json.loads(out.read_text(encoding="utf-8"))["days"]["2026-12-24"]["docs"][0]
    assert set(doc) == {"ticker", "scripcode", "link", "time", "headline_label", "headline_kind", "sha256", "pages",
                        "chars", "doc_label", "doc_kind", "status"}


def test_a_second_run_the_same_day_adds_documents(tmp_path):
    out, sp = tmp_path / "docs.json", tmp_path / "seen.json"
    e1, s1 = _run([_item()])
    D.write(e1, s1, ID, "", out=out, seen_path=sp)
    e2, s2 = _run([_item(link="https://www.bseindia.com/b.pdf")], seen=s1)
    D.write(e2, s2, ID, "", out=out, seen_path=sp)
    day = json.loads(out.read_text())["days"]["2026-12-24"]
    assert len(day["docs"]) == 2
    assert day["counts"]["read"] == 2 and sum(day["cross"].values()) == 2          # counts rebuilt from the day's docs


# ---- isolation from the engine (owner, 2026-12-24) ------------------------------------------------------------------
def test_pypdf_is_not_in_the_engine_base_install():
    assert "pypdf" not in (ROOT / "pyproject.toml").read_text(encoding="utf-8").lower()


def test_the_risk_scan_does_not_reference_7b():
    for p in (ROOT / "scripts" / "eod_risk_scan.py", ROOT / ".github" / "workflows" / "cron-eod-risk-scan.yml"):
        assert "filings_docs" not in p.read_text(encoding="utf-8")


def test_the_7b_job_installs_pypdf_in_its_own_step_and_commits_only_its_files():
    wf = (ROOT / ".github" / "workflows" / "cron-filings-docs.yml").read_text(encoding="utf-8")
    assert re.search(r'cron: "30 12 \* \* 1-5"', wf)
    assert re.search(r"pip install .*pypdf==\d", wf)
    adds = re.findall(r"git add (\S+)", wf)
    assert adds and set(adds) <= {"results/filings_docs.json", "results/filings_docs_seen.json"}


def test_the_code_caps_match_the_method_file():
    m = METHOD.read_text(encoding="utf-8")
    for needle, val in (("PDFs downloaded per run | ", D.MAX_DOCS), ("time per download | ", D.DOWNLOAD_TIMEOUT_S),
                        ("pages read per PDF | first ", D.MAX_PAGES)):
        assert f"{needle}{val}" in m
    assert "5 MB" in m and D.MAX_PDF_BYTES == 5 * 1024 * 1024
    assert "3 min" in m and D.STEP_BUDGET_S == 180 and f"{D.EXTRACT_TIMEOUT_S} s" in m
    assert "fewer than **60** documents" in m


# ---- real extraction (needs pypdf: runs in the 7b workflow, skips elsewhere) ------------------------------------------
def test_pypdf_extracts_a_synthetic_pdf_in_the_isolated_child():
    pytest.importorskip("pypdf")
    got = D.extract_text(_pdf("Intimation of invocation of pledge\non promoter shares"))
    assert got.get("pages") == 1, got
    assert D.label_document(got["text"]) == ("RED", "pledge_invoked")


def test_a_corrupt_pdf_is_a_parse_error_not_a_crash():
    pytest.importorskip("pypdf")
    got = D.extract_text(b"%PDF-1.4\n garbage")
    assert "error" in got or not (got.get("text") or "").strip()
