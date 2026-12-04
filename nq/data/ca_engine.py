"""Corporate-action recognition and resolution, from three independent signals. Ships in SHADOW mode.

Signals for a (symbol, ex-date D):
  (a) EXCHANGE gap     g = bhavcopy open(D) / bhavcopy close(previous session), RAW exchange prices.
      DEVIATION FROM THE 2026-11-29 SPEC, measured 2026-11-29: the spec's factor f = prev_close(D) / close(D-1)
      is identically 1 on NSE's files - neither sec_bhavdata_full's PREV_CLOSE, the legacy cm bhavcopy's
      PREVCLOSE nor the PR zip's PREV_CL_PR is adjusted for a bonus or split (VGL FV split ex 2026-11-27:
      prev_close 52.81 = the 26-Nov close, open 21.99; GAIL 1:1 bonus ex 2019-07-09: prev_close 302.10, open
      151.00). So (a) is the ex-date opening gap, and an announced ratio F is CONSISTENT with it when the implied
      ex-date move g / F - 1 is within GAP_TOL (20%, the widest NSE price band). A raw gap cannot match a ratio "within 0.2%".
  (b) ANNOUNCEMENT     NSE corporate-actions listing API (purpose / ratio / ex-date) and, independently, the
      exchange's corporate-action file in the daily PR zip on the archive host (bcDDMMYYYY.csv). BSE is a third
      source when reachable (it returned 403 to scripts on 2026-11-20). Reachability is recorded.
  (c) VENDOR           the vendor close disagrees with the exchange close by > 1% (after removing the vendor's own
      dividend back-adjustment) - the history re-adjustment the cron's ADJ_JUMP guard sees.

Classification:
  BONUS a:b -> factor b / (a + b)        SPLIT face value x -> y -> factor y / x
  DIVIDEND   announced cash dividend (credited; raw exchange prices are never dividend-adjusted)
  DEMERGER / RIGHTS / SCHEME / OTHER   the announcement says so
  VENDOR_ERROR   the vendor disagrees with the exchange close by > 1%.
                 DEVIATION FROM THE SPEC, stated: the spec's test "vendor gap > 15% while f is within 0.2% of 1"
                 alone would quarantine a GENUINE crash (APLAPOLLO 2026-11-23: vendor and exchange both fell 21%).
                 A vendor error is a disagreement with the exchange, so that is the test.
  An exchange gap > 15% with NO announcement while the announcement source is reachable is a genuine price move:
  nothing to resolve.

Resolution (policy in config/ca_engine.json, owner-editable):
  AUTO_APPLY   BONUS/SPLIT announced for D, and the exchange gap on D is consistent with the ratio (g / F - 1 within
               GAP_TOL). Two announcement sources that disagree on the ratio -> HOLD.
  PROVISIONAL  no announcement source reachable, and the exchange gap is within STD_TOL (3%) of exactly one
               standard ratio: apply, flag single-source, re-confirm next scan, revert if (b) later contradicts.
  VENDOR_ERROR quarantine the vendor rows (nq.data.data_quarantine.vendor_exchange_record) and price from the
               bhavcopy until the vendor agrees within 1% for 5 sessions.
  DIVIDEND     credit cash per share to held positions on the ex-date; no price adjustment.
  HOLD         anything else: the existing corporate-action hold, plus a health line naming the event.

Modes: off | shadow | auto. SHADOW decides and logs, and applies nothing. Only the owner switches to auto,
after 4 clean shadow weeks. This module is pure except ``append_events`` (append-only audit file).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd


def _exdate(x):
    """Ex-date from either source: ISO 'YYYY-MM-DD' (exchange bc file) or '07-Sep-2026' (listing API). ISO is
    parsed first: reading it day-first turned 2026-09-07 into 9 July (found 2026-11-29)."""
    t = pd.to_datetime(str(x).strip(), format="%Y-%m-%d", errors="coerce")
    return t if pd.notna(t) else pd.to_datetime(x, format="mixed", dayfirst=True, errors="coerce")

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "ca_engine.json"
EVENTS = ROOT / "results" / "ca_events.jsonl"

F_TOL = 0.002            # factor equality between two announcement sources
AGREE_TOL = 0.005        # factor agreement between a logged decision and an announcement (confirm / revert)
GAP_TOL = 0.20           # announced ratio F is consistent with the exchange gap g when |g / F - 1| <= this.
                         # ADDED AFTER FIRST LOOK (2026-11-29, was 0.10): the 2019-20 debug replay missed 6 of 51
                         # events whose ex-date open sat 11-19% from the adjusted base. NSE's widest daily price
                         # band is 20%, so a genuine ex-date move can reach 20%; the tolerance is that band.
STD_TOL = 0.03           # PROVISIONAL: the exchange gap is within this of exactly one standard ratio
MOVE_FLAG = 0.15         # an exchange gap (or vendor move) beyond this needs an explanation
SHARE_EVENT_SESSIONS = 10  # GENUINE_MOVE: no share-count-changing event announced within this many sessions
VENDOR_GAP = 0.15        # vendor close-to-close move that needs an explanation
VENDOR_DIFF = 0.01       # vendor vs exchange close disagreement
RELEASE_SESSIONS = 5     # vendor must agree within VENDOR_DIFF this many sessions to leave quarantine
RECORD_SESSIONS = 5      # record-date guard: a bc entry this many sessions either side of the gap

# The owner's PROVISIONAL list (2026-11-29): bonus a:b and face-value splits x->y.
STANDARD_BONUS = [(1, 1), (1, 2), (2, 1), (3, 1), (4, 1), (1, 5), (1, 10)]
STANDARD_SPLIT = [(10, 5), (10, 2), (10, 1), (5, 1), (2, 1)]


def bonus_factor(a: int, b: int) -> float:
    """Bonus a:b = a new shares for every b held -> price factor b / (a + b)."""
    return b / (a + b)


def split_factor(x: float, y: float) -> float:
    return y / x


def standard_factors() -> list[tuple[str, str, float]]:
    out = [("BONUS", f"{a}:{b}", bonus_factor(a, b)) for a, b in STANDARD_BONUS]
    out += [("SPLIT", f"FV {x}->{y}", split_factor(x, y)) for x, y in STANDARD_SPLIT]
    return out


def match_standard(f: float, tol: float = STD_TOL) -> tuple[str, str, float] | None:
    """The standard bonus/split whose factor matches f within tol (relative); None if none or ambiguous."""
    hits = [s for s in standard_factors() if abs(f / s[2] - 1) <= tol]
    factors = {round(h[2], 9) for h in hits}
    return hits[0] if len(factors) == 1 else None


# ------------------------------------------------------------------------------------------- announcements
_BONUS = re.compile(r"bonus\s*(\d+)\s*:\s*(\d+)", re.I)
_SPLIT = re.compile(r"(?:split|splt|sub[\s-]*division).*?(?:from|frm)\s*r[se]\.?\s*([\d.]+).*?to\s*r[se]\.?\s*([\d.]+)", re.I)
_DIV = re.compile(r"div(?:idend)?[^\d]*?(?:rs|re)\.?\s*([\d.]+)", re.I)


def parse_announcement(subject: str) -> dict:
    """{'kind', 'factor', 'ratio', 'cash'} from an NSE corporate-action subject line."""
    s = " ".join(str(subject or "").split())
    m = _BONUS.search(s)
    if m and "debenture" not in s.lower() and "preference" not in s.lower():
        a, b = int(m.group(1)), int(m.group(2))
        return {"kind": "BONUS", "factor": bonus_factor(a, b), "ratio": f"{a}:{b}", "cash": None}
    m = _SPLIT.search(s)
    if m:
        x, y = float(m.group(1)), float(m.group(2))
        if y < x:
            return {"kind": "SPLIT", "factor": split_factor(x, y), "ratio": f"FV {x:g}->{y:g}", "cash": None}
    low = s.lower()
    for word, kind in (("demerger", "DEMERGER"), ("rights", "RIGHTS"), ("scheme", "SCHEME"), ("arangement", "SCHEME"),
                       ("arrangement", "SCHEME"), ("amalgamation", "SCHEME"), ("capital reduction", "CAPITAL_REDUCTION"),
                       ("consolidation", "CONSOLIDATION"), ("buy back", "NONE"), ("buyback", "NONE")):
        if word in low:
            return {"kind": kind, "factor": None, "ratio": None, "cash": None}
    m = _DIV.search(s)
    if m:
        return {"kind": "DIVIDEND", "factor": None, "ratio": None, "cash": float(m.group(1))}
    # HOLD FILTER (owner 2026-11-29): only purposes that change the share count or the price create an event.
    # AGM, EGM, buyback, interest / redemption and anything else unrecognised never do.
    return {"kind": "NONE", "factor": None, "ratio": None, "cash": None}


# ------------------------------------------------------------------------------------------- symbol changes
# NSE's corporate-actions API reports every event under the CURRENT ticker (HEG's 2026-09-07 demerger is listed as
# HEGAM, the name it took on 2026-09-22), while prices, the exchange bc file and the live book use the ticker IN
# FORCE on the day. Announcements are therefore mapped to the point-in-time ticker through NSE's own symbol-change
# file (nsearchives.nseindia.com/content/equities/symbolchange.csv; measured 2026-11-29).
SYMCHG_URL = "https://nsearchives.nseindia.com/content/equities/symbolchange.csv"
SYMCHG_CACHE = ROOT / ".cache" / "symchg" / "symbolchange.csv"


def load_symbol_changes(path: Path = SYMCHG_CACHE, fetch: bool = True) -> pd.DataFrame:
    """old, new, effective (Timestamp). Fetched once (archive host) and cached; empty frame if unavailable."""
    import io
    raw = None
    if Path(path).exists():
        raw = Path(path).read_bytes()
    elif fetch:
        try:
            import requests
            r = requests.get(SYMCHG_URL, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124",
                                                  "Referer": "https://www.nseindia.com/", "Accept": "*/*"}, timeout=40)
            if r.status_code == 200:
                raw = r.content
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_bytes(raw)
        except Exception:  # noqa: BLE001
            raw = None
    if not raw:
        return pd.DataFrame(columns=["old", "new", "effective"])
    df = pd.read_csv(io.BytesIO(raw), header=None, encoding="latin-1", dtype=str)
    df = df.iloc[1:, 1:4]
    df.columns = ["old", "new", "effective"]
    df["old"], df["new"] = df["old"].str.strip(), df["new"].str.strip()
    df["effective"] = pd.to_datetime(df["effective"].str.strip(), format="%d-%b-%Y", errors="coerce")
    return df.dropna(subset=["effective"])


def pit_symbol(sym: str, day, changes: pd.DataFrame) -> str:
    """The ticker in force on ``day`` for a CURRENT ticker ``sym`` (walks renames backwards)."""
    cur, d = sym, pd.Timestamp(day)
    for _ in range(10):
        hit = changes[(changes["new"] == cur) & (changes["effective"] > d)] if len(changes) else changes
        if not len(hit):
            return cur
        cur = hit.sort_values("effective").iloc[0]["old"]
    return cur


def aliases(sym: str, changes: pd.DataFrame) -> set:
    """Every ticker linked to ``sym`` through renames, in either direction (sym included)."""
    out, todo = {sym}, [sym]
    while todo and len(changes):
        x = todo.pop()
        for y in set(changes.loc[changes["old"] == x, "new"]) | set(changes.loc[changes["new"] == x, "old"]):
            if y not in out:
                out.add(y)
                todo.append(y)
    return out


def announcements_frame(rows: list[dict], changes: pd.DataFrame | None = None) -> pd.DataFrame:
    """NSE corporate-actions API rows -> symbol, ex_date, subject + parsed kind/factor/ratio/cash."""
    out = []
    for r in rows or []:
        ex = _exdate(r.get("exDate"))
        if pd.isna(ex) or not r.get("symbol"):
            continue
        sym = str(r["symbol"]).strip()
        if changes is not None and len(changes):
            sym = pit_symbol(sym, ex, changes)
        out.append({"symbol": sym, "ex_date": ex.normalize(), "subject": str(r.get("subject", "")).strip(),
                    **parse_announcement(r.get("subject", ""))})
    return pd.DataFrame(out, columns=["symbol", "ex_date", "subject", "kind", "factor", "ratio", "cash"])


# ------------------------------------------------------------------------------------------- exchange factors
def exchange_factors(bhav: pd.DataFrame, series=("EQ", "BE", "BZ")) -> pd.DataFrame:
    """symbol, date, last_close (previous session's close), open, close, f = open / last_close: the raw ex-date
    gap (see the module docstring for why this is not prev_close / last_close)."""
    b = bhav[bhav["series"].isin(series)].sort_values(["symbol", "date"])
    b = b.drop_duplicates(["symbol", "date"], keep="first")
    b = b.assign(last_close=b.groupby("symbol")["close"].shift(1))
    b = b[b["last_close"].notna() & (b["last_close"] > 0) & b["open"].notna() & (b["open"] > 0)]
    return b.assign(f=b["open"] / b["last_close"])[["symbol", "date", "last_close", "open", "close", "f"]]


# ------------------------------------------------------------------------------------------- decisions
@dataclass
class Decision:
    symbol: str
    date: str
    classification: str                     # BONUS SPLIT DIVIDEND DEMERGER RIGHTS SCHEME OTHER VENDOR_ERROR
    rule: str                               # AUTO_APPLY PROVISIONAL VENDOR_ERROR DIVIDEND HOLD
    factor: float | None = None
    ratio: str | None = None
    cash: float | None = None
    sources: dict = field(default_factory=dict)
    note: str = ""
    owner_question: str | None = None


def _fmt(f):
    return "n/a" if f is None else f"{f:.4f}"


def classify(symbol: str, date, f: float | None, ann: dict | None, *, ann_reachable: bool,
             vendor_close: float | None = None, exchange_close: float | None = None,
             vendor_move: float | None = None, last_close: float | None = None,
             ann2: dict | None = None, provisional: bool = True, share_event_near: bool = False,
             record_entry: dict | None = None) -> Decision | None:
    """One (symbol, date). f = the exchange's raw ex-date gap (open / previous close). None = nothing to resolve."""
    d = str(pd.Timestamp(date).date())
    src = {"exchange_gap": None if f is None else round(float(f), 6), "announcement": ann.get("subject") if ann else None,
           "announcement_2": ann2.get("subject") if ann2 else None, "announcement_reachable": bool(ann_reachable),
           "vendor_close": vendor_close, "exchange_close": exchange_close,
           "vendor_move": None if vendor_move is None else round(float(vendor_move), 6)}
    big_gap = f is not None and abs(f - 1) > MOVE_FLAG
    vendor_disagrees = (vendor_close is not None and exchange_close and abs(vendor_close / exchange_close - 1) > VENDOR_DIFF)
    a = ann or ann2
    if a and a["kind"] in ("BONUS", "SPLIT"):
        if ann and ann2 and ann2["kind"] in ("BONUS", "SPLIT") and abs(ann["factor"] / ann2["factor"] - 1) > F_TOL:
            return Decision(symbol, d, a["kind"], "HOLD", f, a["ratio"], None, src, "the two announcement sources disagree",
                            f"{symbol} {d}: {ann['subject']!r} vs {ann2['subject']!r}. Which ratio is right?")
        if f is None:
            return Decision(symbol, d, a["kind"], "PENDING", a["factor"], a["ratio"], None, src,
                            "announced; no exchange prices for the ex-date yet - decided when the exchange prices it")
        resid = f / a["factor"] - 1
        if abs(resid) <= GAP_TOL:
            return Decision(symbol, d, a["kind"], "AUTO_APPLY", a["factor"], a["ratio"], None, src,
                            f"announced ratio consistent with the exchange gap (implied ex-date move {100 * resid:+.1f}%)")
        return Decision(symbol, d, a["kind"], "HOLD", a["factor"], a["ratio"], None, src,
                        "announced ratio inconsistent with the exchange gap",
                        f"{symbol} {d}: announced {a['subject']!r} (factor {a['factor']:.4f}) but the exchange opened at "
                        f"{f:.4f} x the previous close (implied move {100 * resid:+.1f}%). Which is right?")
    if a and a["kind"] in ("DEMERGER", "SCHEME", "RIGHTS", "CONSOLIDATION", "CAPITAL_REDUCTION"):
        return Decision(symbol, d, a["kind"], "HOLD", f, None, None, src, "share-count-changing corporate action",
                        f"{symbol} {d}: {a['subject']!r}, exchange gap {_fmt(f)}. How should the position be treated?")
    if a and a["kind"] == "DIVIDEND":
        return Decision(symbol, d, "DIVIDEND", "DIVIDEND", f, None, a["cash"], src,
                        "cash dividend: credit per share, no price adjustment")
    if vendor_disagrees:
        return Decision(symbol, d, "VENDOR_ERROR", "VENDOR_ERROR", f, None, None, src,
                        f"vendor close disagrees with the exchange by {100 * (vendor_close / exchange_close - 1):+.1f}% "
                        "with no bonus or split announced for this date")
    # GENUINE_MOVE (owner rule 2026-11-29): a vendor gap > 15% where the vendor and exchange closes agree within 1%
    # and no share-count-changing event is announced within 10 sessions is a genuine price move; the engine's
    # corporate-action hold is released automatically (logged).
    if (vendor_move is not None and abs(vendor_move) > MOVE_FLAG and vendor_close is not None and exchange_close
            and abs(vendor_close / exchange_close - 1) <= VENDOR_DIFF and ann_reachable and not share_event_near):
        return Decision(symbol, d, "GENUINE_MOVE", "GENUINE_MOVE", f, None, None, src,
                        f"vendor moved {100 * vendor_move:+.1f}% with the exchange (closes agree within 1%) and no "
                        "share-count-changing event within 10 sessions: hold released")
    if big_gap and not ann_reachable:
        std = match_standard(f)
        # RECORD-DATE GUARD (owner, 2026-12-04; E2 data audit). The raw gap alone may not create a bonus/split factor:
        # on 2020-03-23 BRIGADE, HAL and ONGC opened ~16% down in the crash and matched a 1:5 bonus. PROVISIONAL now
        # needs a record-date entry of the same kind from the exchange's bc file within RECORD_SESSIONS sessions
        # (`record_entry`); without one the event HOLDs. Only ever turns an apply into a hold.
        rec_ok = (record_entry is not None and std is not None and record_entry.get("kind") == std[0])
        if std and provisional and rec_ok:
            return Decision(symbol, d, std[0], "PROVISIONAL", std[2], std[1], None, src,
                            "single source: the exchange gap matches a standard ratio and no announcement source "
                            "was reachable; re-confirm next scan")
        return Decision(symbol, d, std[0] if std else "UNEXPLAINED", "HOLD", f, std[1] if std else None, None, src,
                        "unexplained exchange gap, sources unreachable" if not std or rec_ok or not provisional else
                        "gap matches a standard ratio but no record-date entry supports it (record-date guard)",
                        f"{symbol} {d}: the exchange opened at {f:.4f} x the previous close, "
                        + (f"matching {std[0]} {std[1]} (PROVISIONAL is off)" if std else "matching no standard ratio")
                        + ", and no announcement source was reachable. What happened?")
    return None      # a genuine price move (announcements reachable, nothing announced) or nothing at all


# ------------------------------------------------------------------------------------------- applying
def apply_split_or_bonus(pos: dict, f: float) -> dict:
    """A held position after a BONUS/SPLIT with price factor f: shares / f; entry, stop, target and band x f.
    R multiple and rupee P&L are unchanged by construction; the ex-date gap itself is not a stop event."""
    out = dict(pos)
    out["shares"] = pos["shares"] / f
    for k in ("entry", "entry_price", "stop", "atr_stop", "target", "band_low", "band_high", "current_price"):
        if pos.get(k) is not None:
            out[k] = pos[k] * f
    out["ca_adjusted"] = {"factor": f, "before": {k: pos.get(k) for k in ("shares", "entry", "entry_price", "stop", "target")}}
    return out


def stop_triggered(pos_after: dict, low_on_ex_date: float) -> bool:
    """The ex-date gap never triggers the stop: the comparison is against the ADJUSTED stop."""
    stop = pos_after.get("stop", pos_after.get("atr_stop"))
    return stop is not None and low_on_ex_date <= stop


def bonus_lots(lots: list[dict], a: int, b: int, allotment_date) -> list[dict]:
    """BONUS a:b: a new zero-cost lot of held_units * a / b, acquired on the allotment date (assumed ex-date + 1
    session; CONFIRM WITH CA). Existing lots keep their cost and acquisition dates."""
    held = sum(l["units"] for l in lots)
    return [dict(l) for l in lots] + [{"units": held * a / b, "cost_per_unit": 0.0, "acquired": str(pd.Timestamp(allotment_date).date()),
                                       "note": "bonus lot; allotment date assumed ex-date + 1 session - CONFIRM WITH CA"}]


def split_lots(lots: list[dict], f: float) -> list[dict]:
    """SPLIT with factor f: units / f, cost per unit x f (total cost apportioned), acquisition dates unchanged."""
    return [{**l, "units": l["units"] / f, "cost_per_unit": l["cost_per_unit"] * f} for l in lots]


def credit_dividend(pos: dict, cash_per_share: float) -> dict:
    out = dict(pos)
    out["dividends_received"] = pos.get("dividends_received", 0.0) + pos["shares"] * cash_per_share
    return out


# ------------------------------------------------------------------------------------------- vendor quarantine
def vendor_release(vendor: pd.Series, exchange: pd.Series, since) -> bool:
    """True once the vendor agrees with the exchange within VENDOR_DIFF for RELEASE_SESSIONS consecutive sessions."""
    j = pd.concat([vendor, exchange], axis=1, keys=["v", "x"]).dropna()
    j = j[j.index >= pd.Timestamp(since)]
    ok = (j["v"] / j["x"] - 1).abs() <= VENDOR_DIFF
    run = 0
    for v in ok:
        run = run + 1 if v else 0
        if run >= RELEASE_SESSIONS:
            return True
    return False


# ------------------------------------------------------------------------------------------- scan driver
def load_config(path: Path = CONFIG) -> dict:
    cfg = {"mode": "shadow", "auto_apply": True, "provisional": False, "vendor_error_quarantine": True,
           "dividend_credit": True}
    if path.exists():
        cfg.update(json.loads(path.read_text(encoding="utf-8")))
    if cfg["mode"] not in ("off", "shadow", "auto"):
        raise ValueError(f"ca_engine.mode must be off|shadow|auto, got {cfg['mode']!r}")
    return cfg


SHARE_COUNT_KINDS = ("BONUS", "SPLIT", "RIGHTS", "DEMERGER", "SCHEME", "CONSOLIDATION", "CAPITAL_REDUCTION")
_PRIORITY = {"BONUS": 0, "SPLIT": 0, "DEMERGER": 1, "SCHEME": 1, "CONSOLIDATION": 1, "CAPITAL_REDUCTION": 1,
             "RIGHTS": 2, "DIVIDEND": 4, "NONE": 9}


def _keyed(a: pd.DataFrame | None, names: set) -> dict:
    """(symbol, ex_date) -> the most consequential announcement that day (a bonus beats a same-day dividend).
    A bonus and a split on the same ex-date combine: factor = the product, kind = the first, subject joined."""
    if a is None or not len(a):
        return {}
    out: dict = {}
    for r in a[a["symbol"].isin(names)].drop_duplicates(["symbol", "ex_date", "subject"]).itertuples(index=False):
        k = (r.symbol, pd.Timestamp(r.ex_date))
        cur = out.get(k)
        if cur and cur["kind"] in ("BONUS", "SPLIT") and r.kind in ("BONUS", "SPLIT") and cur["ratio"] != r.ratio:
            out[k] = dict(cur, factor=cur["factor"] * r.factor, ratio=f"{cur['ratio']} + {r.ratio}",
                          subject=f"{cur['subject']} + {r.subject}")
        elif cur is None or _PRIORITY.get(r.kind, 9) < _PRIORITY.get(cur["kind"], 9):
            out[k] = r._asdict()
    return out


def decide(names, bhav: pd.DataFrame, ann: pd.DataFrame | None, *, ann_reachable: bool,
           vendor: dict[str, pd.Series] | None = None, since=None, ann2: pd.DataFrame | None = None,
           provisional: bool = True) -> list[Decision]:
    """Every decision for ``names`` on sessions >= since, from the three signals.

    ``ann`` is the NSE listing API, ``ann2`` the exchange's bc file (either may be None). ``ann_reachable`` is True
    when at least one announcement source answered. Only rows that carry an announcement, an exchange gap beyond
    MOVE_FLAG, or a vendor close are classified."""
    names = set(names)
    ef = exchange_factors(bhav[bhav["symbol"].isin(names)])
    if since is not None:
        ef = ef[ef["date"] >= pd.Timestamp(since)]
    by_key, by_key2 = _keyed(ann, names), _keyed(ann2, names)
    allann = pd.concat([x for x in (ann, ann2) if x is not None and len(x)], ignore_index=True) \
        if any(x is not None and len(x) for x in (ann, ann2)) else pd.DataFrame(columns=["symbol", "ex_date", "kind", "cash"])
    divs = allann[(allann["kind"] == "DIVIDEND") & allann["symbol"].isin(names)].drop_duplicates(["symbol", "ex_date"])
    closes = ef.set_index(["symbol", "date"])["last_close"] if len(ef) else pd.Series(dtype=float)

    # The vendor series is dividend-adjusted (yfinance auto_adjust=True): before a cash dividend's ex-date its closes
    # sit below the exchange's by (1 - cash / close). Compare like with like: scale the exchange close by the product
    # of the announced dividends whose ex-date falls after D.
    def _div_scale(sym, day):
        f = 1.0
        for r in divs[(divs["symbol"] == sym) & (divs["ex_date"] > day)].itertuples(index=False):
            lc = closes.get((sym, pd.Timestamp(r.ex_date)))
            if lc and r.cash:
                f *= 1 - r.cash / lc
        return f

    vendor = vendor or {}
    keys = set(by_key) | set(by_key2)
    share_dates: dict = {}
    for kk, v in list(by_key.items()) + list(by_key2.items()):
        if v["kind"] in SHARE_COUNT_KINDS:
            share_dates.setdefault(kk[0], set()).add(kk[1])
    sym_sessions = {sym: list(g["date"]) for sym, g in exchange_factors(bhav[bhav["symbol"].isin(names)]).groupby("symbol")} \
        if share_dates else {}

    def _share_near(sym, day, n=SHARE_EVENT_SESSIONS):
        ds = share_dates.get(sym)
        if not ds:
            return False
        sess = sym_sessions.get(sym) or []
        if day in sess:
            i = sess.index(day)
            lo, hi = sess[max(0, i - n)], sess[min(len(sess) - 1, i + n)]
        else:
            lo, hi = day - pd.Timedelta(days=15), day + pd.Timedelta(days=15)
        return any(lo <= x <= hi for x in ds)
    def _record_near(sym, day, n=RECORD_SESSIONS):
        """A bc-file (ann2) BONUS/SPLIT entry for sym within n sessions of day, else None (record-date guard)."""
        sess = sym_sessions_all.get(sym) or []
        if day in sess:
            i = sess.index(day)
            lo, hi = sess[max(0, i - n)], sess[min(len(sess) - 1, i + n)]
        else:
            lo, hi = day - pd.Timedelta(days=10), day + pd.Timedelta(days=10)
        for (s2, d2), v in by_key2.items():
            if s2 == sym and lo <= d2 <= hi and v["kind"] in ("BONUS", "SPLIT"):
                return v
        return None
    sym_sessions_all = {sym: list(g["date"]) for sym, g in ef.groupby("symbol")} if by_key2 else {}
    mask = (ef["f"] - 1).abs() > MOVE_FLAG
    mask |= pd.Series([(s, d) in keys for s, d in zip(ef["symbol"], ef["date"])], index=ef.index)
    mask |= ef["symbol"].isin(set(vendor))
    out: list[Decision] = []
    seen = set()
    for r in ef[mask].itertuples(index=False):
        k = (r.symbol, pd.Timestamp(r.date))
        an, an2 = by_key.get(k), by_key2.get(k)
        vc = vm = None
        vs = vendor.get(r.symbol)
        if vs is not None and k[1] in vs.index:
            vc = float(vs[k[1]])
            prev = vs[vs.index < k[1]]
            vm = vc / float(prev.iloc[-1]) - 1 if len(prev) else None
        dec = classify(r.symbol, r.date, float(r.f), an, ann2=an2, ann_reachable=ann_reachable, vendor_close=vc,
                       provisional=provisional, share_event_near=_share_near(r.symbol, k[1]),
                       record_entry=_record_near(r.symbol, k[1]),
                       exchange_close=float(r.close) * (_div_scale(r.symbol, k[1]) if vc is not None else 1.0),
                       vendor_move=vm, last_close=float(r.last_close))
        if dec:
            out.append(dec)
        seen.add(k)
    for k in keys - seen:                  # announced, no exchange row yet (e.g. a future ex-date)
        an, an2 = by_key.get(k), by_key2.get(k)
        a = an or an2
        if a["kind"] in ("BONUS", "SPLIT") and (since is None or k[1] >= pd.Timestamp(since)):
            out.append(classify(k[0], k[1], None, an, ann2=an2, ann_reachable=ann_reachable))
    return _collapse_vendor_errors([d for d in out if d is not None])


def _collapse_vendor_errors(ds: list[Decision]) -> list[Decision]:
    """One VENDOR_ERROR event per symbol: dated at its first session, with the session count and range."""
    ve: dict[str, list[Decision]] = {}
    rest = []
    for d in ds:
        (ve.setdefault(d.symbol, []) if d.rule == "VENDOR_ERROR" else rest).append(d)
    for sym, group in ve.items():
        group.sort(key=lambda d: d.date)
        first = group[0]
        first.note = (f"{first.note}; {len(group)} session(s) {group[0].date}..{group[-1].date}")
        first.sources["sessions"] = [g.date for g in group]
        rest.append(first)
    return sorted(rest, key=lambda d: (d.date, d.symbol))


def provisional_reverts(events: list[dict], ann: pd.DataFrame, *, ann_reachable: bool) -> list[Decision]:
    """Re-confirm earlier PROVISIONAL decisions once the announcement source is reachable.

    A provisional event is CONFIRMED (no action) when an announcement of the same kind exists for that symbol and
    ex-date with a factor within AGREE_TOL; otherwise it is REVERTED: the undo record (1 / factor) is applied."""
    if not ann_reachable:
        return []
    keyed = {(r.symbol, str(pd.Timestamp(r.ex_date).date())): r._asdict() for r in ann.itertuples(index=False)}         if ann is not None and len(ann) else {}
    done = {(e["symbol"], e["date"]) for e in events if e.get("rule") in ("REVERT", "CONFIRMED")}
    out = []
    for e in events:
        if e.get("rule") != "PROVISIONAL" or (e["symbol"], e["date"]) in done:
            continue
        a = keyed.get((e["symbol"], e["date"]))
        ok = a is not None and a["kind"] == e["classification"] and a["factor"] and abs(e["factor"] / a["factor"] - 1) <= AGREE_TOL
        out.append(Decision(e["symbol"], e["date"], e["classification"], "CONFIRMED" if ok else "REVERT", e["factor"],
                            e.get("ratio"), None, {"announcement": a["subject"] if a else None, "announcement_reachable": True},
                            "provisional confirmed by the announcement" if ok else
                            "provisional REVERTED: the announcement contradicts it (undo factor applied)"))
        done.add((e["symbol"], e["date"]))
    return out


def summary_line(decisions: list[Decision], mode: str) -> str:
    n = {r: sum(d.rule == r for d in decisions) for r in ("AUTO_APPLY", "PROVISIONAL", "HOLD", "VENDOR_ERROR", "DIVIDEND",
                                                          "PENDING", "GENUINE_MOVE")}
    verb = "would be " if mode == "shadow" else ""
    return (f"corporate actions ({mode}): {n['AUTO_APPLY']} {verb}auto-applied, {n['PROVISIONAL']} {verb}provisional, "
            f"{n['HOLD']} held (owner), {n['VENDOR_ERROR']} vendor errors {verb}quarantined, {n['DIVIDEND']} dividends, "
            f"{n['PENDING']} announced and pending, {n['GENUINE_MOVE']} genuine moves released")


# ------------------------------------------------------------------------------------------- audit
def _line_hash(prev: str, payload: dict) -> str:
    return hashlib.sha256((prev + json.dumps(payload, sort_keys=True, default=str)).encode()).hexdigest()


def append_events(decisions: list[Decision], *, mode: str, scan_as_of: str, positions: dict | None = None,
                  path: Path = EVENTS) -> int:
    """Append one row per decision. Never rewrites: each row carries the hash of the previous row, and an
    (symbol, date, rule, scan_as_of) already logged is skipped, so a re-run of the same scan adds nothing."""
    rows = read_events(path)
    have = {(r["symbol"], r["date"], r["rule"], r["scan_as_of"]) for r in rows}
    prev = rows[-1]["hash"] if rows else ""
    new = []
    for d in decisions:
        key = (d.symbol, d.date, d.rule, scan_as_of)
        if key in have:
            continue
        pos = (positions or {}).get(d.symbol)
        after = None
        if pos and d.rule in ("AUTO_APPLY", "PROVISIONAL") and d.factor:
            after = apply_split_or_bonus(pos, d.factor)
        elif pos and d.rule == "REVERT" and d.factor:
            after = apply_split_or_bonus(pos, 1 / d.factor)
        elif pos and d.rule == "DIVIDEND" and d.cash:
            after = credit_dividend(pos, d.cash)
        payload = {**asdict(d), "mode": mode, "scan_as_of": scan_as_of, "applied": mode == "auto" and after is not None,
                   "position_before": pos, "position_after": after,
                   "undo": {"factor_inverse": (1 / d.factor) if d.factor else None} if after else None}
        payload["hash"] = _line_hash(prev, payload)
        prev = payload["hash"]
        new.append(payload)
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            for p in new:
                fh.write(json.dumps(p, sort_keys=True, default=str) + "\n")
    return len(new)


def read_events(path: Path = EVENTS) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def verify_events(path: Path = EVENTS) -> bool:
    prev = ""
    for r in read_events(path):
        h = r.pop("hash")
        if _line_hash(prev, r) != h:
            return False
        prev = h
    return True


# ------------------------------------------------------------------------------------------- per-scan driver
ANN_API = "https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date={a}&to_date={b}"


def fetch_announcements(start, end, session=None) -> tuple[list[dict], bool, str]:
    """(rows, reachable, note) from NSE's corporate-actions listing for ex-dates in [start, end]. One request."""
    import requests
    s = session or requests.Session()
    hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
           "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-actions",
           "Accept": "application/json, text/plain, */*"}
    url = ANN_API.format(a=pd.Timestamp(start).strftime("%d-%m-%Y"), b=pd.Timestamp(end).strftime("%d-%m-%Y"))
    try:
        r = s.get(url, headers=hdr, timeout=40)
        if r.status_code != 200:
            return [], False, f"HTTP {r.status_code}"
        j = r.json()
        return (j if isinstance(j, list) else []), True, f"{len(j)} rows"
    except Exception as exc:  # noqa: BLE001 - unreachable is a recorded state, not a crash
        return [], False, f"{type(exc).__name__}: {exc}"


def fetch_bc_file(start, end, session=None) -> tuple[list[dict], bool, str]:
    """(rows, reachable, note) from the exchange's corporate-action file in each day's PR zip on the archive host
    (bcDDMMYYYY.csv: SERIES, SYMBOL, EX_DT, PURPOSE). Independent of the listing API. Cached like the bhavcopy."""
    import io
    import zipfile

    from nq.data import bhavcopy as BC
    pol = BC._Polite(session)
    rows, got, days = [], 0, 0
    for ts in pd.bdate_range(start, end):
        days += 1
        try:
            code, body = BC._cached(pol, f"{BC.HOST}/archives/equities/bhavcopy/pr/PR{ts:%d%m%y}.zip", f"pr_{ts:%Y%m%d}.zip")
        except BC.SourceBlocked as exc:
            return rows, got > 0, f"blocked: {exc}"
        if code != 200 or body[:2] != b"PK":
            continue
        got += 1
        z = zipfile.ZipFile(io.BytesIO(body))
        name = next((n for n in z.namelist() if n.lower().startswith("bc")), None)
        if not name:
            continue
        df = pd.read_csv(io.BytesIO(z.read(name)), dtype=str)
        for r in df[df["SERIES"].str.strip() == "EQ"].itertuples(index=False):
            rows.append({"symbol": r.SYMBOL.strip(), "exDate": r.EX_DT, "subject": str(r.PURPOSE).strip()})
    seen, uniq = set(), []
    for r in rows:
        k = (r["symbol"], r["exDate"], r["subject"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq, got > 0, f"{got}/{days} PR zips, {len(uniq)} EQ rows"


def run_scan(*, names, vendor_ohlcv: dict, positions: dict, scan_as_of, results_dir: Path, cfg: dict | None = None,
             bhav_fetch=None, ann_fetch=fetch_announcements, bc_fetch=fetch_bc_file, lookback_days: int = 14) -> dict:
    """One scan's corporate-action pass. In SHADOW it decides, logs and writes the summary; it applies nothing.
    Never raises: any failure is written into the summary as the reason nothing was decided."""
    cfg = cfg or load_config()
    out = {"mode": cfg["mode"], "scan_as_of": str(pd.Timestamp(scan_as_of).date()), "reachability": {},
           "decisions": [], "owner_questions": [], "summary": None, "error": None}
    if cfg["mode"] == "off":
        out["summary"] = "corporate actions: engine off"
        return out
    try:
        from nq.data import bhavcopy as BC
        asof = pd.Timestamp(scan_as_of).normalize()
        since = asof - pd.Timedelta(days=lookback_days)
        try:
            res = (bhav_fetch or BC.backfill)(str((since - pd.Timedelta(days=10)).date()), str(asof.date()))
            out["reachability"]["bhavcopy"] = "blocked: " + res["blocked"] if res.get("blocked") else "ok"
        except Exception as exc:  # noqa: BLE001
            out["reachability"]["bhavcopy"] = f"failed: {type(exc).__name__}: {exc}"
        bhav = BC.load()
        bhav = bhav[pd.to_datetime(bhav["date"]) >= since - pd.Timedelta(days=10)] if len(bhav) else bhav
        rows, reachable, note = ann_fetch(since - pd.Timedelta(days=30), asof + pd.Timedelta(days=30))
        out["reachability"]["nse_announcements"] = ("ok, " if reachable else "unreachable, ") + note
        ann = announcements_frame(rows, load_symbol_changes())
        try:
            rows2, reach2, note2 = bc_fetch(since - pd.Timedelta(days=10), asof)
        except Exception as exc:  # noqa: BLE001
            rows2, reach2, note2 = [], False, f"{type(exc).__name__}: {exc}"
        out["reachability"]["exchange_bc_file"] = ("ok, " if reach2 else "unreachable, ") + note2
        ann2 = announcements_frame(rows2)
        reachable = reachable or reach2
        vendor = {}
        for t in names:
            df = vendor_ohlcv.get(t)
            if df is not None and len(df) and "Close" in df:
                c = df["Close"].copy()
                c.index = pd.DatetimeIndex(c.index).tz_localize(None).normalize() if getattr(c.index, "tz", None) else pd.DatetimeIndex(c.index).normalize()
                vendor[t] = c[c.index >= since - pd.Timedelta(days=10)]
        if len(bhav):
            decisions = decide(names, bhav, ann, ann_reachable=reachable, vendor=vendor, since=since, ann2=ann2,
                               provisional=bool(cfg.get("provisional", False)))
        else:
            decisions = []
            out["error"] = "no bhavcopy rows: nothing decided"
        both = pd.concat([x for x in (ann, ann2) if len(x)], ignore_index=True) if (len(ann) or len(ann2)) else ann
        decisions += provisional_reverts(read_events(results_dir / EVENTS.name), both, ann_reachable=reachable)
        append_events(decisions, mode=cfg["mode"], scan_as_of=out["scan_as_of"], positions=positions,
                      path=results_dir / EVENTS.name)
        for d in decisions:
            d.sources["held"] = d.symbol in (positions or {})
        out["decisions"] = [asdict(d) for d in decisions]
        out["owner_questions"] = [d.owner_question for d in decisions if d.owner_question]
        out["summary"] = summary_line(decisions, cfg["mode"])
    except Exception as exc:  # noqa: BLE001 - a reporting pass never withholds the book
        out["error"] = f"{type(exc).__name__}: {exc}"
        out["summary"] = f"corporate actions ({cfg['mode']}): FAILED - {out['error']}"
    (results_dir / "ca_shadow.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return out
