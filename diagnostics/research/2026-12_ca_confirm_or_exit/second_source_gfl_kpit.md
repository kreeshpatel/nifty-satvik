# GFLLIMITED and KPIT demerger ratios: second documentary source (owner 2026-12-08, B1)

**Purpose.** In the v2-final hand-check (`handcheck_v2final.md`), two of the three disagreements were demergers where the
rule restated on a register factor that the exchange bc text does not state. The owner asked for a check of both
ratios against a second documentary source. **The pre-stated hand-check is NOT re-graded**: it stays 47/50 (94%),
condition 2 still fails, and v2-final stays SHADOW. The live decision is at the January review.

**Method.** The second source for a demerger is the company's cost-of-acquisition apportionment notice under
Income Tax Act s.49(2C)/(2D). It states the share of the pre-demerger cost kept by the demerged (listed) company.
That share is a **net-book-value** ratio, while the register factor is a **market-price** ratio (the ex-date open
over the cum close). The two agree only when the market values both businesses in proportion to their book
values. So this check confirms the event and gives a book-value reference. It cannot confirm a price factor
exactly. [inferred]

| event | register factor the rule used (price kept) | ex-date close ratio | company notice (cost kept by the listed company) | relative gap, notice vs register |
|---|---|---|---|---|
| GFLLIMITED 2019-08-06 | 1/8.7213 = 0.1147 | (register value) | 25.58% (Rs 255.80 of Rs 1,000; 74.42% to the resulting company, Gujarat Fluorochemicals) | +123% |
| KPIT 2019-01-24 | 0.5952 | 0.6231 | 56.64% kept by Birlasoft, the listed company (43.36% to KPIT Engineering) | −4.8% |

Sources [measured, read 2026-12-08]: GFL notice on the BSE corporate-filings host (search result
`bseindia.com/xml-data/corpfiling/AttachHis/…`, apportionment 74.42% / 25.58%). Birlasoft cost-apportionment
notice dated 2019-03-15: https://www.birlasoft.com/sites/default/files/resources/downloads/investors/costapportionment.pdf.
Both are summaries of public company filings; nothing is copied into the repo.

**Result.**
- **KPIT:** the second source agrees with the register factor within 5% relative (0.5664 vs 0.5952) [measured].
  The event and its size are confirmed to the precision the source allows.
- **GFLLIMITED:** the second source does **not** confirm the factor. Book value says the listed company kept 25.6%
  of the cost. The market priced the remaining business at 11.5% of the cum close [measured]. The demerger itself
  is confirmed (1:1 share entitlement, ex-date agrees) [measured]. The size of the price factor rests on one
  source, the exchange price gap.
- Neither result changes the hand-check grade. For the January review, a ratio that can be confirmed by a document
  is the stricter test, and GFLLIMITED is the case it would fail. [inferred]

Not done: the vendor factor (the vendor series carries no demerger adjustment for either name; the register
column reads `NOT_IN_VENDOR_CACHE` for GFLLIMITED).
