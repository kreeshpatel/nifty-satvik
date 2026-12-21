"""Filings reader 7a: label the exchange's one-line announcements for held and called names (swing desk step 3).

REPORT-ONLY (phase A). It never changes a call, an exit, a stop, a size, the risk scan's level or the RED issue. It
writes results/filings_reader.json, which the owner brief and the owner page show in their own "Filings" section.

Source: the exchange's daily PR zip on the archive host, member anDDMMYYYY.txt (symbol, category, one line of text;
no filing link, no time of day), read by scripts/eod_risk_scan.fetch_pr_feeds. The full reader that opens the filing
document (7b) stays blocked until an announcements source passes the step-1 probe.

Labels come from a CLOSED list, frozen in diagnostics/research/2026-12_filings_reader_METHOD.md before any build:
  RED   auditor resignation; fraud / forensic audit / siphoning; default or a rating cut to D; insolvency (IBC / NCLT);
        a SEBI or exchange order against the company or its promoters; pledge invoked; trading suspended; tax search
  AMBER CEO / CFO / MD resignation; promoter sale disclosure; a rating cut not to D; material litigation
  OTHER everything else
A results miss is out of scope: the one-line text does not carry the numbers.

Keywords decide first. Only rows the keywords leave open, and whose category is not on a fixed harmless list, go to
the model, all in ONE batched call a day. The model call is OFF unless FILINGS_AI=on and ANTHROPIC_API_KEY are both
set (the owner approves the spend first). With it off, or past the cap, open rows read AMBER "not classified".
Normally one call a day; hard caps: MAX_CALLS_PER_DAY calls a day and MONTHLY_USD_CAP a month, read from the cost log before every call.

    python scripts/filings_reader.py [--date YYYY-MM-DD] [--no-write]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

OUT = ROOT / "results" / "filings_reader.json"
SEEN = ROOT / "results" / "filings_seen.json"
COST_LOG = ROOT / "results" / "filings_ai_cost.jsonl"
ISSUED = ROOT / "results" / "issued_calls.json"
SCHEMA = 1
KEEP_DAYS = 60
SEEN_DAYS = 30

MODEL = "claude-haiku-5-5"                 # design doc module 7: "cheapest model"
# Haiku 5.5 list price for prompts up to 100K tokens, from the Claude API reference table cached 2026-11-03 [assumed
# current]; re-check on the pricing page before the owner turns the call on.
USD_PER_MTOK_IN, USD_PER_MTOK_OUT = 0.10, 0.50
MAX_CALLS_PER_DAY = 5
MONTHLY_USD_CAP = 3.0
MAX_ROWS_PER_CALL = 60

# ---- the closed list (keep in step with the METHOD file; the tests read both) ---------------------------------------
_SEBI = r"(\bsebi\b|securities and exchange board of india)"
RED_RULES = (
    ("auditor_resignation", r"resign\w*\b.{0,60}(?<!internal )(?<!cost )(?<!secretarial )\bauditors?\b"
                            r"|(?<!internal )(?<!cost )(?<!secretarial )\bauditors?\b.{0,40}resign"),
    ("fraud_forensic", r"\bfraud\b|forensic audit|siphon|diversion of funds|misappropriat"),
    ("default_or_d_rating", r"\bdefault(ed)?\b.{0,40}(payment|interest|principal|loan|debenture|ncd|repayment)"
                            r"|(rating|rated).{0,60}\b(d|default)\b(?![a-z])|credit rating.{0,40}\bd\b"),
    ("insolvency", r"\bnclt\b.{0,80}(admit|admission|initiat)|\bcirp\b.{0,40}(initiat|commence|admit)"
                   r"|(admit|admission|initiat)\w*.{0,60}(corporate insolvency|insolvency resolution process|\bcirp\b)"),
    ("regulator_order", _SEBI + r".{0,60}\b(order|penalt|show cause|debar|restrain|impound|adjudicat)"
                        r"|\b(order|penalt|show cause|debar|adjudicat)\w*.{0,60}" + _SEBI),
    ("pledge_invoked", r"(invocation|invoked|invoke)\b.{0,40}pledge|pledge.{0,40}(invocation|invoked)"),
    ("trading_suspended", r"suspension of trading|trading.{0,20}suspended|suspends? trading"),
    ("tax_search", r"\b(income tax|it department|gst|dgg?i|enforcement directorate|\bed\b).{0,40}(search|raid|survey)"
                   r"|(search|raid|survey).{0,40}(income tax|tax authorit|enforcement directorate)"),
)
# ADDED AFTER FIRST LOOK (lead-quant reviews of #313 and the owner's check, 2026-12-17/21; listed in the METHOD file):
# a negation word just before the matched words ("no invocation of pledge", "not aware of any income tax search")
# leaves that match open. The window is the 40 characters before the match, cut at the nearest clause break
# (". ", ";", ":" or a newline), so a negation in another sentence never reaches it. Every match of every rule is
# checked: a row reads RED (or AMBER) if ANY match is not negated.
NEGATION_NEAR = r"\b(no|not|nil|never|nor|without)\b"
NEGATION_WINDOW = 40
CLAUSE_BREAK = r"\.\s|;|:|\n"


def _negated(s: str, start: int) -> bool:
    w = s[max(0, start - NEGATION_WINDOW):start]
    cuts = [m.end() for m in re.finditer(CLAUSE_BREAK, w)]
    return bool(re.search(NEGATION_NEAR, w[cuts[-1]:] if cuts else w))


def _live_match(rx: str, s: str) -> bool:
    """True if any match of rx in s is not negated. Overlapping matches are all tried (a lookahead at every start), so
    a greedy first match cannot swallow a later one ("no invocation of pledge in Q1; pledge invoked by lender")."""
    return any(not _negated(s, m.start()) for m in re.finditer(f"(?=(?:{rx}))", s))


AMBER_RULES = (
    ("key_officer_resignation", r"(resignation|resigned|resigns|cessation).{0,80}\b(ceo|cfo|chief executive|chief financial"
                                r"|managing director|\bmd\b|whole[- ]time director)"),
    ("promoter_sale", r"promoter.{0,40}(sale|sold|disposal|dispose|offer for sale)|\bofs\b"),
    ("rating_cut", r"downgrad|revised downward|lowered|outlook.{0,30}(revised )?to negative|negative outlook"),
    ("material_litigation", r"litigation|lawsuit|arbitral award|court order|winding up petition"),
)
HARMLESS = (r"trading window|newspaper (publication|advertisement)|loss of share certificate|duplicate share certificate"
            r"|\bagm\b|annual general meeting|book closure|record date|investor (meet|presentation|conference)"
            r"|analysts?/?(institutional)? investor meet|copy of newspaper|certificate under regulation|esop|esos"
            r"|allotment of (equity )?shares under|compliance certificate|shareholding pattern|change in address"
            r"|disclosure under regulation 30.{0,20}(meet|call)|earnings call|transcript|audio recording")
# Boilerplate removed before the rules run: the regulation a filing is made UNDER ("Regulation 30 of SEBI (LODR)
# Regulations, 2015") names SEBI in almost every disclosure, and business order wins ("receipt of work order") use
# the word "order". Neither is an event on the list.
NOISE = (r"sebi\s*\([^)]{0,120}\)\s*(regulations?)?(,?\s*\d{4})?|regulation\s+\d+[a-z]?(\s*\(\d+\))?"
         r"|sebi (listing|lodr|takeover|sast|pit|insider|ica?dr)[a-z ,()]{0,60}regulations?(,?\s*\d{4})?"
         r"|(receipt|receiving|bagging|award|placement|execution) of (an? |the )?(new )?(work|purchase|export|supply"
         r"|repeat|epc) orders?|(work|purchase|export|supply|repeat|epc) orders?|orders? (worth|valued at|for supply)")
LABELS = ("RED", "AMBER", "OTHER")
KINDS = tuple(k for k, _ in RED_RULES) + tuple(k for k, _ in AMBER_RULES) + ("other",)


def label_keywords(category: str, text: str = "") -> tuple[str | None, str | None]:
    """(label, kind) from the closed list, or (None, None) when the keywords leave the row open. RED wins over AMBER;
    a harmless category reads OTHER without a model call."""
    s = re.sub(NOISE, " ", f"{category} {text}".lower())
    t = re.sub(NOISE, " ", text.lower())
    hit = False                       # a rule matched, but every match was negated: the row stays open
    for k, rx in RED_RULES:
        # a default disclosure category is filed for nil statements too: the text itself must state the default
        src = t if k == "default_or_d_rating" else s
        if _live_match(rx, src):
            return "RED", k
        hit = hit or bool(re.search(rx, src))
    for k, rx in AMBER_RULES:
        if _live_match(rx, s):
            return "AMBER", k
        hit = hit or bool(re.search(rx, s))
    if hit:
        return None, None
    if re.search(HARMLESS, s):
        return "OTHER", "other"
    return None, None


def row_id(r: dict) -> str:
    return hashlib.sha1(f"{r['file_date']}|{r['symbol']}|{r['category']}|{r['text']}".encode()).hexdigest()[:16]


# ---- cost log and caps -------------------------------------------------------------------------------------------
def spend(cost_rows: list[dict], today: str) -> tuple[int, float]:
    """(calls today, USD this calendar month) from the cost log."""
    calls = sum(int(r.get("calls", 0)) for r in cost_rows if r.get("date") == today)
    usd = sum(float(r.get("usd", 0.0)) for r in cost_rows if str(r.get("date", ""))[:7] == today[:7])
    return calls, usd


def read_cost_log(path: Path = COST_LOG) -> list[dict]:
    try:
        return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
    except FileNotFoundError:
        return []


def ai_enabled() -> bool:
    return os.environ.get("FILINGS_AI", "").strip().lower() == "on" and bool(os.environ.get("ANTHROPIC_API_KEY"))


# ---- the one batched model call ----------------------------------------------------------------------------------
PROMPT = """You label Indian stock-exchange announcements for a fund that holds these stocks. Each row is one
announcement: a category and one line of text, nothing more. Give each row exactly one label from this closed list.

RED (thesis-breaking): auditor_resignation; fraud_forensic (fraud, forensic audit, siphoning, diversion of funds);
default_or_d_rating (a missed payment, or a credit rating cut to D); insolvency (IBC / NCLT admission, CIRP);
regulator_order (a SEBI or exchange order, penalty or debarment against the company or its promoters);
pledge_invoked; trading_suspended; tax_search (an income-tax, GST or ED search, raid or survey).
AMBER: key_officer_resignation (CEO, CFO, MD or whole-time director); promoter_sale; rating_cut (not to D);
material_litigation.
OTHER: everything else, kind "other".

Use only what the row says. If the row does not clearly describe one of the RED or AMBER events, label it OTHER.
Return one entry per row, with its index i, and a reason of at most 15 words."""

SCHEMA_OUT = {
    "type": "object",
    "properties": {"labels": {"type": "array", "items": {
        "type": "object",
        "properties": {"i": {"type": "integer"}, "label": {"type": "string", "enum": list(LABELS)},
                       "kind": {"type": "string", "enum": list(KINDS)}, "reason": {"type": "string"}},
        "required": ["i", "label", "kind", "reason"], "additionalProperties": False}}},
    "required": ["labels"], "additionalProperties": False,
}


def classify_ai(rows: list[dict], client) -> tuple[dict[int, dict], dict]:
    """One messages call for up to MAX_ROWS_PER_CALL rows. Returns ({i: {label, kind, reason}}, usage row).
    Raises on an API error; the caller treats the rows as not classified."""
    body = "\n".join(f"{i}. [{r['symbol']}] {r['category']}: {r['text'][:300]}" for i, r in enumerate(rows))
    resp = client.messages.create(
        model=MODEL, max_tokens=4000, output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA_OUT}},
        system=PROMPT, messages=[{"role": "user", "content": body}])
    tin, tout = resp.usage.input_tokens, resp.usage.output_tokens
    use = {"model": MODEL, "calls": 1, "tokens_in": tin, "tokens_out": tout,
           "usd": round(tin / 1e6 * USD_PER_MTOK_IN + tout / 1e6 * USD_PER_MTOK_OUT, 6), "stop_reason": resp.stop_reason}
    out: dict[int, dict] = {}
    if resp.stop_reason != "end_turn":
        return out, use
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        for x in json.loads(text).get("labels", []):
            if isinstance(x.get("i"), int) and 0 <= x["i"] < len(rows) and x.get("label") in LABELS:
                out[x["i"]] = {"label": x["label"], "kind": x.get("kind") or "other", "reason": str(x.get("reason"))[:160]}
    except (ValueError, AttributeError):
        pass
    return out, use


# ---- the run -----------------------------------------------------------------------------------------------------
def run(today: str, an_rows: list[dict] | None, names: set[str], seen: dict, cost_rows: list[dict], *,
        client=None, ai_on: bool = False) -> tuple[dict, dict, list[dict]]:
    """Pure apart from the injected client. Returns (day entry, updated seen-map, new cost rows)."""
    entry = {"date": today, "source": "nse_archive_pr_an", "labels": [], "counts": {}, "data_missing": an_rows is None,
             "ai": {"enabled": ai_on, "model": MODEL if ai_on else None, "calls": 0, "usd": 0.0, "cap_hit": False,
                    "note": None}}
    new_cost: list[dict] = []
    if an_rows is None:
        entry["ai"]["note"] = "announcements file unreachable: nothing read"
        return entry, seen, new_cost
    rows = [r for r in an_rows if r["symbol"] in names]
    before = set(seen)                 # ids labelled on an earlier run: a retried open row is not "new"
    fresh = []
    for r in rows:
        rid = row_id(r)
        if rid in seen and not (ai_on and str(seen[rid]).startswith("open|")):
            continue          # labelled before; a row left open is retried once the model is on
        lab, kind = label_keywords(r["category"], r["text"])
        fresh.append({"id": rid, "symbol": r["symbol"], "file_date": r["file_date"], "category": r["category"],
                      "text": r["text"][:300], "label": lab, "kind": kind, "by": "keywords" if lab else None})
    open_rows = [x for x in fresh if x["label"] is None]
    if open_rows and ai_on and client is not None:
        for k in range(0, len(open_rows), MAX_ROWS_PER_CALL):
            calls, usd = spend(cost_rows + new_cost, today)
            if calls >= MAX_CALLS_PER_DAY or usd >= MONTHLY_USD_CAP:
                entry["ai"]["cap_hit"] = True
                break
            chunk = open_rows[k:k + MAX_ROWS_PER_CALL]
            try:
                got, use = classify_ai(chunk, client)
            except Exception as exc:  # noqa: BLE001 - fail-open: the rows stay "not classified"
                entry["ai"]["note"] = f"model call failed ({type(exc).__name__})"
                break
            new_cost.append({"date": today, **use, "rows": len(chunk), "cap_hit": False})
            entry["ai"]["calls"] += 1
            entry["ai"]["usd"] = round(entry["ai"]["usd"] + use["usd"], 6)
            for i, x in enumerate(chunk):
                if i in got:
                    x.update({"label": got[i]["label"], "kind": got[i]["kind"], "by": "model", "reason": got[i]["reason"]})
    elif open_rows and not ai_on:
        entry["ai"]["note"] = "model call off (FILINGS_AI not on, or no key): open rows read AMBER not classified"
    for x in fresh:
        if x["label"] is None:
            x.update({"label": "AMBER", "kind": "not_classified", "by": "none"})
        seen[x["id"]] = ("open|" if x["kind"] == "not_classified" else "") + x["file_date"]
    entry["labels"] = sorted(fresh, key=lambda x: ({"RED": 0, "AMBER": 1, "OTHER": 2}[x["label"]], x["symbol"]))
    entry["counts"] = {lv: sum(1 for x in fresh if x["label"] == lv) for lv in LABELS}
    entry["counts"]["rows_for_held_or_called"] = len(rows)
    entry["counts"]["new"] = sum(1 for x in fresh if x["id"] not in before)
    entry["counts"]["retried"] = len(fresh) - entry["counts"]["new"]
    lo = str((pd.Timestamp(today) - pd.Timedelta(days=SEEN_DAYS)).date())
    seen = {k: v for k, v in seen.items() if str(v).split("|")[-1] >= lo}
    return entry, seen, new_cost


def watched_names() -> set[str]:
    """Held and called names: issued calls FILLED or WINDOW_OPEN, plus the ₹10L book's holdings."""
    names: set[str] = set()
    try:
        rows = json.loads(ISSUED.read_text(encoding="utf-8")).get("rows") or []
        names |= {r["ticker"] for r in rows if r.get("state") in ("FILLED", "WINDOW_OPEN")}
    except Exception:  # noqa: BLE001
        pass
    try:
        import eod_risk_scan as E
        if E.POSITION_LOG.exists():
            book, _ = E.book_positions(pd.read_csv(E.POSITION_LOG), lambda t: None)
            names |= {p["ticker"] for p in book}
    except Exception:  # noqa: BLE001
        pass
    return names


def write(entry: dict, seen: dict, new_cost: list[dict]) -> None:
    try:
        doc = json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        doc = {}
    days = doc.get("days") or {}
    prev = days.get(entry["date"])
    if prev:      # a second run the same day adds to that day's labels and spend, never drops them
        mine = {x["id"]: x for x in entry["labels"]}
        entry["labels"] = [mine.pop(x["id"], x) for x in prev.get("labels", [])] + list(mine.values())
        for lv in LABELS:
            entry["counts"][lv] = sum(1 for x in entry["labels"] if x["label"] == lv)
        entry["counts"]["new"] = entry["counts"].get("new", 0) + (prev.get("counts") or {}).get("new", 0)
        pa = prev.get("ai") or {}
        entry["ai"]["calls"] += pa.get("calls", 0)
        entry["ai"]["usd"] = round(entry["ai"]["usd"] + pa.get("usd", 0.0), 6)
        entry["ai"]["cap_hit"] = entry["ai"]["cap_hit"] or bool(pa.get("cap_hit"))
    days[entry["date"]] = entry
    keep = sorted(days)[-KEEP_DAYS:]
    doc.update({"_doc": "Filings reader 7a, report-only (scripts/filings_reader.py; swing desk step 3). Labels the "
                        "exchange's one-line announcements for held and called names from a closed list. Never drives a "
                        "trade, the risk scan's level or the RED issue.",
                "schema_version": SCHEMA, "days": {d: days[d] for d in keep}})
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    SEEN.write_text(json.dumps({"_doc": "row ids already labelled (dedupe), pruned after 30 days", "seen": seen},
                               indent=0) + "\n", encoding="utf-8")
    if new_cost:
        with COST_LOG.open("a", encoding="utf-8") as fh:
            for r in new_cost:
                fh.write(json.dumps(r) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(argv)
    import eod_risk_scan as E
    from nq.data import trading_calendar as TC
    today = a.date or str(TC.today_ist())
    try:
        _bm, _bc, an, note = E.fetch_pr_feeds(today, lookback_days=5, with_an=True)
    except Exception as exc:  # noqa: BLE001 - fail-open
        an, note = None, f"PR zips failed ({type(exc).__name__})"
    try:
        seen = json.loads(SEEN.read_text(encoding="utf-8")).get("seen") or {}
    except Exception:  # noqa: BLE001
        seen = {}
    on = ai_enabled()
    client = None
    if on:
        import anthropic
        client = anthropic.Anthropic()
    entry, seen, new_cost = run(today, an, watched_names(), seen, read_cost_log(), client=client, ai_on=on)
    entry["feed_note"] = note
    print(json.dumps({"date": today, "counts": entry["counts"], "ai": entry["ai"], "feed": note,
                      "red": [(x["symbol"], x["kind"]) for x in entry["labels"] if x["label"] == "RED"]}, indent=1))
    if not a.no_write:
        write(entry, seen, new_cost)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
