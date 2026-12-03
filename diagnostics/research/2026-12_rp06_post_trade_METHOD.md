# RP-06 — post-trade grade of every CLOSED issued call — METHOD (committed before any compute)

**Class: MEASUREMENT (a record).** No rule is proposed, no trial, no sealed read, no live change. **Standing counts:
screens 25 · sealed opens 4 · n_trials 3.**

**Goal line.** RP-06 / SYS-12 trade grader (IDEA-27, post-trade process vs outcome): separate whether the live calls
lost money because the process was broken or because the market and the stocks went against a process that was
followed.

**Sources:**
- `results/issued_calls.json`: rows with `state == "EXITED"`, as of its `as_of`, at main `07f0038`;
- `results/paper_trades_10l.jsonl`, for the ₹10L-book flag and shares where held;
- the trade-accounting standard: #229, implemented in `scripts/call_metrics.py:304` `apply_accounting`. R is on the
  card stop: `r_multiple`, with `r_net` reported beside it.
- **`results/stop_record_weekly.json` is not on main yet** (the first scan that writes it publishes on 2026-12-05).
  So the stop and exit checks use the call record's own fields and the price data, stated.
- Prices: the live scan cache (2025-01-30..2026-11-27; path and sha256 recorded). Index: the Midcap 150 TRI.
  Clusters: the PIT peer clusters.

## 1. PROCESS score, 0–5 (one point each, rule fixed here)

1. **Inside the stated buy zone:** `band_low` ≤ fill ≤ `band_high`. `buy_zone_low..high` are used instead where the
   card printed them (cards from 2026-08-12).
2. **Size matched the stated rule:** the size is within 1% (relative) of the rule size.
   - Rule: shares = min(2% × ₹10L / (entry − stop0), 20% × ₹10L / entry), at the fill. In rupees,
     `size_inr` = min(₹20,000 / risk_per_share × fill, ₹2,00,000).
3. **Stop honoured at the rule's level:** `stop0` equals the card `stop` within 0.5%.
   - For stop exits (`stop`, `stop_part`), the exit is at or after a session whose **weekly close** is below the
     stop, and the exit date is the next session's open (live rule: weekly-close trigger, next-open fill).
   - It is checked on the price cache: the last weekly close before `exit_date` < stop0 (or the current stop for
     `stop_part`, which is not recorded, so stop0 is used and stated).
4. **Exit followed the rule:** `exit_reason` ∈ {stop, stop_part, sma_break, time, pattern/tranche}, and the
   `exit_price` equals that session's open within 0.5% (next-open fill).
5. **Slippage within the pre-stated band:** |fill / that session's open − 1| ≤ the engine's tier slippage
   (`config.py:60`: 0.05% large / 0.22% mid / 0.40% small). Tier by the name's 20-day rupee ADV (> ₹100 cr large,
   > ₹10 cr mid, else small) [assumed tiering].
   - In a paper record the fill is the modelled open, so this point is a data-integrity check. It passes by
     construction unless the record and the vendor open disagree, stated.

**Good process = score ≥ 4.**

## 2. OUTCOME split in R (designed R = `r_multiple`)

- risk = card entry − stop0.
- **Slippage:** R_slip = −(fill − card_entry) / risk.
- **Gap overshoot beyond the stop** (stop exits): R_gap = −max(0, stop0 − exit_price) / (fill − stop0).
- **Market:** R_mkt = β × r_mkt × fill / (fill − stop0).
  - β: OLS on Midcap 150 TRI daily returns over the 126 sessions before entry, as-of aligned (the #242 fix).
  - r_mkt: the TRI return from the close before entry to the close before exit.
- **Sector cluster:** R_clu = (r_cluster − r_mkt) × fill / (fill − stop0). r_cluster is the equal-weight PIT peer
  cluster return (#242 definition).
- **Stock-specific:** R_stock = R − R_mkt − R_clu − R_gap − R_slip (the residual).
- Partials (`stop_part`) make the price-based terms approximate. The residual absorbs it, stated.

**Also per call:**
- **hybrid R** = R × (entry − stop0) / max(entry − stop0, weekly ATR13) (the #244 definition, live cache);
- **excess R** = R − r_mkt × fill / (fill − stop0).

**Good outcome = R > 0.**

## 3. Outputs

- A per-call table: process points, score, the R components, designed / hybrid / excess R, ₹10L-held flag.
- **The 2×2 counts** (good/bad process × good/bad outcome).
- The **average process score**.
- **The share of live loss by source** over losing calls: Σ component / Σ R. The components are market, cluster,
  stock-specific, gap and slippage.
- No rule is proposed; this is a record.

## 4. Artifact checks to answer

1. A small sample (n ≈ 22 closed calls), all in one regime (2026-07..11).
2. The residual stock-specific term absorbs partial-exit approximations.
3. The stop-honoured check uses stop0 for `stop_part` (the ratcheted stop is unrecorded).
4. Slippage is by construction in a paper record.
5. The vendor-adjusted cache vs the fills (dividends).

## 5. Replica

A fresh `blind-replica` re-derives, from this document only:
- the process scores;
- the 2×2 counts;
- the loss shares (market / stock / gap).

Agreement within 5%, or explained.
