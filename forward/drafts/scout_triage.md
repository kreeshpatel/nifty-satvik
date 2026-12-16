# Scout ideas triage

2026-12-13. Reading and classification only: no backtest, no outcome evaluated (research freeze to 2027-01-01).

**Source.** `C:/nifty-satvik/research/scout/`, 5 files, 57 ideas: 2026-10-20 (12), 2026-11-09 (12), 2026-11-16 (11), 2026-11-30 (11), 2026-12-07 (11). Only the first is committed. Ideas, sources and prior-test notes are taken from the digests; the sources were not re-read for this table [inferred from the digests unless stated].

**Verdicts.** DRAFT-for-registry 2 · PARK 20 · DROP 35. Two ideas survive a strict read. Most of the rest are measurement methods, or members of a family already tested or drafted.

F-numbers are the registry drafts in `forward/strategy_lab/registry.yaml`. "Data" reads: in the repo or on the owner's machine / reachable from Actions. Owner-time rule: anything intraday, daily or using F&O fails.

**Correction.** The 2026-12-07 digest marked arXiv 2611.39750 (SCOUT-49) "abstract only" and stated its finding. Only its title had been seen. The claim is withdrawn until the paper is read.

| id | idea | source, date | reason family | who loses to us, and why | already covered | data: have / Actions | Indian-market fit | verdict |
|---|---|---|---|---|---|---|---|---|
| SCOUT-01 | Live-vs-backtest decision diff (six defects) | arXiv 2610.21846, 2026-10; digest 10-20 | data-engineering | none claimed | replay-parity tests; row 28; run b2bda70 | yes / yes | ok | **PARK**: measurement, already run once; repeat after the price-basis change |
| SCOUT-02 | Smooth-path momentum (information discreteness) | Da-Gurun-Warachka; Goyal et al.; digest 10-20 | underreaction | inattentive holders who miss many small moves | O-003 reject; seat-key run b2bda70 | yes / yes | ok | **PARK**: tested twice on our books; momentum family |
| SCOUT-03 | Volatility-managed momentum | Barroso-Santa-Clara via CXO; digest 10-20 | risk control | leveraged holders selling in crashes | O-009, 0095 KILL, IDEA-19 | yes / yes | ok | **PARK**: duplicate of IDEA-19 |
| SCOUT-04 | Anytime-valid (e-value) referee for admitting factors | arXiv 2609.27051, 2026-09; digest 10-20 | data-engineering | none claimed | - | yes / yes | n/a | **PARK**: method for the forward wall, not a strategy; January agenda |
| SCOUT-05 | IC and P&L correlation are not identified | arXiv 2609.09588, 2026-09; digest 10-20 | data-engineering | none claimed | law II | n/a | n/a | **DROP**: theory that supports an existing law |
| SCOUT-06 | [unsourced] Haircut backtests by how extreme the launch regime was | Harbourfront substack; Suhonen et al.; digest 10-20 | data-engineering | none claimed | 0113; plausibility anchors | yes / yes | n/a | **PARK**: primary paper never located; reporting rule, not a strategy |
| SCOUT-07 | Regime-dependent trend allocation | SSRN 6376479 via CXO, 2026; digest 10-20 | risk control | late trend sellers | KILL-09 | yes / yes | ok | **DROP**: regime gate family |
| SCOUT-08 | 10% stop on momentum holdings | Han-Zhou-Zhu via CXO; digest 10-20 | risk control | forced sellers in crashes | KILL-05, KILL-06; 0105/0106/0109 | yes / yes | ok | **DROP**: stop family, tested |
| SCOUT-09 | Relative plus absolute strength momentum, NSE | Sehgal et al. 2024, IJOEM; digest 10-20 | underreaction | slow reactors | O-001, 0086, KILL-09; F15 | yes / yes | ok | **DROP**: absolute filter = trend gate |
| SCOUT-10 | Equal- vs cap-weight switching on dispersion | arXiv 2609.27113, 2026-09; digest 10-20 | risk premium | index holders at concentration peaks | breadth-50 watched pair | yes / yes | ok | **PARK**: the forward pair already measures it |
| SCOUT-11 | Front-loaded execution beats TWAP | arXiv 2610.23749, 2026-10; digest 10-20 | execution-cost | liquidity takers | - | no / no | FAILS: intraday | **DROP**: intraday; impact negligible at our size |
| SCOUT-12 | Puts plus trend for tail risk | arXiv 2607.00883, 2026-07; digest 10-20 | risk control | option sellers | KILL-10 | partly / no | FAILS: options | **DROP**: tail-hedge family |
| SCOUT-13 | Skewness-timed momentum exposure | Bianchi et al., CEPR DP 19030; digest 11-09 | risk control | levered momentum holders in crashes | IDEA-19 | yes / yes | ok | **PARK**: merge into IDEA-19 as one signal of its family |
| SCOUT-14 | Ten momentum definitions on India; use the family | SSRN 7394980 (403, snippet only); digest 11-09 | underreaction | slow reactors | F1-F4; 0133 | yes / yes | ok | **PARK**: family already drafted; abstract unread |
| SCOUT-15 | 52-week-high nearness in India | SSRN 4587697; George-Hwang; digest 11-09 | underreaction | holders anchored on the old high | F2; O-015/0079 | yes / yes | ok | **PARK**: duplicate of F2 |
| SCOUT-16 | Residual momentum | Hanauer-Windmueller; digest 11-09 | underreaction | holders slow on firm news | F1; 0011, 0096 KILL | yes / yes | ok | **PARK**: duplicate of F1 |
| SCOUT-17 | Correlation-based concentration relief at entry | arXiv 2610.26456, 2026-10; digest 11-09 | risk control | none claimed | F11; R3; #244; RP-03 | yes / yes | ok | **PARK**: duplicate of F11 (sector-burst cap) |
| SCOUT-18 | Reproduce the source's sign before testing it | arXiv 2611.09286, 2026-11; digest 11-09 | data-engineering | none claimed | verify-before-report rule 4 | n/a | n/a | **PARK**: worth one line in the method, not a strategy |
| SCOUT-19 | Buying at support is optimal (theory) | arXiv 2610.04990, 2026-10; digest 11-09 | risk premium | none claimed | near-SMA touch finding | n/a | ok | **DROP**: theory only, no data |
| SCOUT-20 | Market breadth predicts index returns | Quantpedia on a 2019 study; digest 11-09 | risk premium | over-extended bulls | KILL-09; S3 no help | yes / yes | ok | **DROP**: regime gate family |
| SCOUT-21 | Boolean factor rules (momentum AND low vol) | arXiv 2611.09834, 2026-11; digest 11-09 | risk premium | lottery-stock buyers | 0014, 0015, 0107; RP-02 | yes / yes | ok | **DROP**: filter cascade, tested |
| SCOUT-22 | [unsourced] Budget 2026 STT change | Groww, ICICI Direct; digest 11-09 | execution-cost | none claimed | cost model | n/a | ok | **DROP**: ops fact, not an idea; delivery unchanged |
| SCOUT-23 | Optimal trading filters under impact | arXiv 2610.24558, 2026-10; digest 11-09 | execution-cost | liquidity takers | - | n/a | ok | **DROP**: impact negligible at our size |
| SCOUT-24 | Three-ETF risk parity | arXiv 2610.36491, 2026-10; digest 11-09 | risk premium | none claimed | RP-02, RP-20 | yes / yes | ok | **DROP**: index-sleeve grid covers it |
| SCOUT-25 | A search can lower its own deflation bar | arXiv 2611.14539, 2026-11; digest 11-16 | data-engineering | none claimed | 0113; lifetime trial count rule | yes / yes | n/a | **PARK**: check on the trial counter, not a strategy |
| SCOUT-26 | Correlation acceleration as a stress trigger | Quantpedia, 2026-11; digest 11-16 | risk control | late hedgers | KILL-09; screen row 24 | yes / yes | FAILS: daily signal | **DROP**: regime family, daily |
| SCOUT-27 | Momentum gap predicts crashes | Huang 2015 via Butt-Virk; digest 11-16 | risk control | late momentum buyers | IDEA-19; 0134 opposite sign | yes / yes | ok | **PARK**: merge into IDEA-19 |
| SCOUT-28 | [unsourced] 20-25 names is the best count for Indian momentum | Capitalmind 2020; digest 11-16 | risk control | none claimed | more-slots finding; RP-02 | yes / yes | ok | **DROP**: vendor backtest, no costs; sizing grid |
| SCOUT-29 | Fixed stops help under gaps | Arratia-Dorador 2019; digest 11-16 | risk control | forced sellers | KILL-05, KILL-07 | yes / yes | ok | **DROP**: stop family, tested |
| SCOUT-30 | Calendar seasonality (turn of month) | arXiv 2611.15657, 2026-11; MUDRA 2017; digest 11-16 | forced flows | investors trading on salary / SIP dates | - | yes / yes | weak: STT and 20% STCG on ~12 round trips a year | **PARK**: source itself finds it negative after costs |
| SCOUT-31 | [unsourced] India factor regime, H1 2026 | Wright Research, 2026-07; digest 11-16 | risk premium | none claimed | benchmark rule | yes / yes | n/a | **DROP**: context, not an idea |
| SCOUT-32 | Per-market nonlinear momentum response | arXiv 2611.15646, 2026-11; digest 11-16 | underreaction | slow reactors | extension-band census | yes / yes | ok | **DROP**: futures; trend family |
| SCOUT-33 | Robust trend design: long lookbacks | SSRN 4677166 via Quantpedia; digest 11-16 | underreaction | slow reactors | F4; 0132 | yes / yes | ok | **DROP**: moving-average length = same bullet |
| SCOUT-34 | Average performance hides dispersion | Quantpedia, 2026-09; digest 11-16 | data-engineering | none claimed | 20-path ensembles | n/a | n/a | **DROP**: already practised |
| SCOUT-35 | [unsourced] Index gains accrue overnight | multibagg.ai; digest 11-16 | risk premium | day traders | - | partly / no | FAILS: daily execution | **DROP**: needs daily trades |
| SCOUT-36 | Earnings-window part of 12-month momentum | Gerard-Jehl, FAJ 2025 (summary); digest 11-30 | information | holders slow to act on results | neighbour KILL-11 (PEAD proxy); 0128 | yes / no: results calendar is local | ok, monthly | **DRAFT-for-registry**: new split of the 0001 signal; differs from KILL-11 (a ranking, not an event trade) |
| SCOUT-37 | [unsourced] Low-turnover tilt inside Indian momentum | freefincal, 2026-03; digest 11-30 | underreaction | attention-driven buyers of heavily traded winners | ADV used only as a control (0118, 0120) | yes / yes | ok, monthly | **DRAFT-for-registry**: blog only; full cost stack needed |
| SCOUT-38 | Realised-IC CUSUM as a signal monitor | arXiv 2611.27992, 2026-11; digest 11-30 | data-engineering | none claimed | lifecycle bands | yes / yes | ok | **PARK**: monitoring method; quarterly-review decision |
| SCOUT-39 | Trend breaks at valuation extremes | SSRN 6867878 via Quantpedia; digest 11-30 | risk premium | late trend followers | KILL-09; 0135 | no PE history / no | ok | **DROP**: under 8 independent windows |
| SCOUT-40 | Plain drawdown stop beats behavioural warning | arXiv 2611.27988, 2026-11; digest 11-30 | risk control | none claimed | lifecycle breaker | no / no | FAILS: crypto | **DROP**: crypto accounts |
| SCOUT-41 | Weekly regime forecasts do not beat base rate | arXiv 2611.26716, 2026-11; digest 11-30 | risk control | none claimed | KILL-09 | n/a | n/a | **DROP**: supports an existing kill |
| SCOUT-42 | Indicators add nothing beyond price in China | arXiv 2611.30584, 2026-11; digest 11-30 | crowd type | indicator traders | O-015/0079 | n/a | n/a | **DROP**: supports an existing finding; relevant to F5's price-only design |
| SCOUT-43 | Allocate by risk, not capital | Quantpedia; digest 11-30 | risk control | none claimed | 0149; RP-02 | yes / yes | ok | **DROP**: sleeve grid covers it |
| SCOUT-44 | Stop plus re-entry fails in emerging markets | Klement 2013 via CXO; digest 11-30 | risk control | none claimed | 0105/0106/0109 | yes / yes | ok | **DROP**: supports existing kills |
| SCOUT-45 | [unsourced] Indian momentum index drawdowns near -70% | Wright Research, freefincal, 2026; digest 11-30 | risk premium | none claimed | RP-26 | yes / yes | n/a | **DROP**: context for the drawdown budget |
| SCOUT-46 | Cost-gated online portfolio selection | arXiv 2611.29552, 2026-11; digest 11-30 | execution-cost | noise traders | no-trade band (ENG-01) | yes / yes | FAILS: daily rebalance | **DROP**: daily |
| SCOUT-47 | Backtest accounting contract; idle cash earns 0% | arXiv 2611.39297, 2026-11; digest 12-07 | data-engineering | none claimed | 0150; RP-20 (arbitrage ballast) | yes / yes | ok | **PARK**: tier-1 measurement; the core book already parks cash in arbitrage |
| SCOUT-48 | EWMA vs 42-day window for the vol target | arXiv 2607.19497, 2026-07; digest 12-07 | risk control | none claimed | O-009 | yes / yes | ok | **PARK**: a variation of O-009 |
| SCOUT-49 | Share of results released after 15:30 | arXiv 2611.39750, 2026-11 (TITLE only); digest 12-07 | information | holders who cannot react overnight | 0128 caveat 3 | yes / no | ok | **PARK**: convention check to run before SCOUT-36 |
| SCOUT-50 | Construction premium: 23,040 specifications | arXiv 2612.01559, 2026-12; digest 12-07 | data-engineering | none claimed | 0133 | n/a | n/a | **DROP**: supports an existing law |
| SCOUT-51 | Matched-benchmark comparisons can be vacuous | arXiv 2611.40781, 2026-11; digest 12-07 | data-engineering | none claimed | benchmark rule | n/a | n/a | **PARK**: one check on our vol-matched tables |
| SCOUT-52 | Causal-network allocation adds nothing | arXiv 2611.39911, 2026-11; digest 12-07 | risk control | none claimed | 0149 | n/a | n/a | **DROP**: supports an existing finding |
| SCOUT-53 | Popular chart scripts fail a pre-registered test | arXiv 2612.02302, 2026-12; digest 12-07 | crowd type | chart-script traders | O-015, KILL-16 | n/a | n/a | **DROP**: supports existing kills |
| SCOUT-54 | Anchored market-regime model | arXiv 2611.41189, 2026-11; digest 12-07 | risk control | late sellers | KILL-09 | partly / partly | ok | **DROP**: regime gate family; hindsight labels |
| SCOUT-55 | Earnings-month seasonality in SPY | Quantpedia, 2026-12; digest 12-07 | risk premium | none claimed | KILL-09 | yes / yes | ok | **DROP**: in-sample, US index timing |
| SCOUT-56 | Correlations move with factor volatility | arXiv 2612.04096, 2026-12; digest 12-07 | risk control | none claimed | SCOUT-26 | n/a | n/a | **DROP**: mechanism note |
| SCOUT-57 | LLM and news signals add nothing | arXiv 2612.04972, 2611.40394, 2612.05866; digest 12-07 | information | none claimed | learning-bot stance | n/a | n/a | **DROP**: supports judging ML on forward data only |

## Duplicates of an existing id

SCOUT-03, 13, 27 -> IDEA-19 · SCOUT-15 -> F2 · SCOUT-16 -> F1 · SCOUT-17 -> F11 · SCOUT-14 -> F1-F4 family · SCOUT-33 -> F4 · SCOUT-07, 09, 20, 26, 39, 41, 54, 55 -> KILL-09 · SCOUT-08, 29 -> KILL-05 · SCOUT-12 -> KILL-10 · SCOUT-53 -> KILL-16 · SCOUT-24, 43 -> RP-02 · SCOUT-48 -> O-009 · SCOUT-02 -> O-003

## The scout itself

- **Runs** [measured, scheduler history]: 6 since 2026-10-20. Five produced a digest (2026-10-20, 11-09, 11-16, 11-30, 12-07). The 2026-11-02 run was stopped after 24 seconds and wrote nothing. No run is listed for the weeks of 2026-10-26 and 2026-11-23 (cause not recorded).
- **Coverage**: SSRN refused automated fetches (403) on 2026-11-09 and 2026-12-07, Alpha Architect on 2026-12-07. The last two digests report no new paper on Indian equities.
- **Format**: consistent enough to read, not to triage by script. All five use one numbered table with a confrontation column, but the class labels vary ("TESTED (strong-ish)", "supports Law II"), and there is no reason-family, who-loses, data or owner-time column.
- **Proposed template for future runs**: keep the prose, and add one machine-readable block per idea:

```yaml
- id: SCOUT-58                 # next free number, never reused
  idea: one line
  sources: [{url: ..., date: 2026-12-01, read: full | abstract | title}]
  family: underreaction | forced_flows | information | risk_premium | overreaction | crowd_type | execution_cost | risk_control | data_engineering
  who_loses: one line, or none
  covered_by: [KILL-09]         # ids only; empty = new
  data: {in_repo: yes | no, actions: yes | no}
  owner_time_ok: yes | no       # no = intraday, daily or F&O
  verdict: DRAFT | PARK | DROP
  why: one line
```

`read:` is the field that would have caught this week's error.
