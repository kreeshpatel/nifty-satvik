# RP-06 addendum — open calls marked at the last close; an all-calls summary — METHOD (committed before compute)

**Class: MEASUREMENT (a record).** No rule, no trial, no live change. **Standing counts: screens 25 · sealed opens 4
· n_trials 3.** It amends `2026-12_rp06_post_trade_METHOD.md`; everything not named here carries over.

**Why** (owner review of #249): a closed-only record is loser-only, because winners are still running.

1. **Open calls.** Every issued call with `state == "FILLED"` (open) in `results/issued_calls.json` as of
   2026-11-27, marked at the last close in the live cache (2026-11-27).
   - **Designed R so far** = (last close − fill) / (fill − stop0). Partial books are ignored for open calls; their
     `r_now` is reported beside it.
   - **Hybrid R** and **excess R** use the #244 definitions (excess vs the Midcap 150 TRI to its last date).
   - **Process score so far, out of 4:** in zone; size rule; stop at the card level (`stop0` vs `stop` within
     0.5%); slippage band. "Exit followed the rule" does not apply yet.
   - The outcome split uses the same components; gap and exit terms are 0 while open.
2. **All-calls summary beside the closed-only one:**
   - count;
   - mean designed / hybrid / excess R;
   - the share of calls with R > 0;
   - the 2×2, where an open call's outcome is marked R > 0 and its process is good at a score ≥ 3 of 4.
3. **Flags:**
   - **MANAPPURAM** is flagged in the table as a vendor-adjustment artifact (fill and exit both 1.00339× the cached
     open).
   - **The stock-specific share is shown with and without USHAMART.**

**Replica:** a fresh `blind-replica` re-derives the all-calls means and the open-call count.
