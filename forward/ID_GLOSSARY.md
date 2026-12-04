# ID glossary — repo mirror of the owner's mind-map IDs

The mind map lives in a claude.ai project that Claude Code cannot read. This file mirrors its IDs, one line each.
Prompts cite these IDs. **When an ID a prompt cites is missing here, ask the owner instead of assuming what it means.**
Source: owner, 2026-12-02. Change a line only on the owner's word.

## STATE — what is measured now

- **ST-01** 60/40 index/arbitrage ~14.97% after tax, p95 DD 24.2% (2017-26)
- **ST-02** blend lost 0/28 windows to static
- **ST-03** 0001 full-run alpha t 0.44
- **ST-04** swing entries ~random, exits carry excess
- **ST-05** call record −0.43R gross, avg loss −1.45R
- **ST-06** books 0.59–0.85 corr to TRI
- **ST-07** tax ~4.5pp + costs ~3pp/yr on blend
- **ST-08** fixed ₹2L notional, rupee risk varies ~7x
- **ST-09** pre-2019 membership survivorship
- **ST-10** post-entry price path uninformative (F0117)
- **ST-11** giveback ratchet fails (F0148)
- **ST-12** live stops tighter than history (F0143)
- **ST-13** stop forensics null (#242); beta-driven stops 48% live vs 23% backtest = live-regime effect, not a property of the book
- **ST-14** sizing at matched risk = current sizing; 20% cap binds on ~100% of fills (#244)
- **ST-15** cluster caps: irregular/path-noise response; parked for the 5-seat book (#244)
- **ST-16** active share 0.93: different names, same momentum factor (#244)

## SYSTEMS

- **SYS-01** data platform
- **SYS-02** research lab
- **SYS-03** company engine (0153: L1 earnings trend, L5 crash risk, L2 surprise timing, L3 seasonality, L4 early reporters)
- **SYS-04** sizing engine (size = min(risk budget / hybrid R unit, 20% notional, ADV cap, cluster headroom))
- **SYS-05** portfolio constructor
- **SYS-06** risk manager
- **SYS-07** execution
- **SYS-08** accounting & tax
- **SYS-09** monitoring
- **SYS-10** governance
- **SYS-11** member product & compliance
- **SYS-12** trade grader

## IDEAS — parked unless a prompt promotes them

- **IDEA-01** written predictions + calibration
- **IDEA-02** reason-based (information) exits
- **IDEA-03** meta-labelling
- **IDEA-19** crash-state momentum scaling
- **IDEA-21** gap-adjusted expected loss
- **IDEA-22** tax clock
- **IDEA-23** active share vs Momentum 50
- **IDEA-24** excess-R scorecard
- **IDEA-25** net-expectancy gate (removes only)
- **IDEA-26** hybrid R = max(entry − stop, 1x weekly ATR)
- **IDEA-27** trade grader (pre-trade skip only; post-trade process vs outcome)
- **IDEA-28** daily EOD risk scan (no price-based exits)
- **IDEA-33** circuit-lock realism: fills at a price-band lock (measured 2026-12, `diagnostics/research/2026-12_circuit_lock/`)

## KILLED — deprioritised, not prohibited

Deprioritised, not prohibited (CLAUDE.md 2026-08-08): retry only with a NEW economic reason AND a pre-registered run under the current harness.


- **KILL-01** ML selector on 5 seats
- **KILL-02** conviction sizing
- **KILL-03** Kelly as raiser
- **KILL-04** tighter ext_cap
- **KILL-05** hard stop
- **KILL-06** wider stop
- **KILL-07** disaster floor
- **KILL-08** price-path exits
- **KILL-09** regime gates
- **KILL-10** tail hedge
- **KILL-11** PEAD proxy
- **KILL-12** stop overrides
- **KILL-13** reversal
- **KILL-14** reshuffle sizing
- **KILL-15** tender signal
- **KILL-16** volume profile/delta/TPO
- **KILL-17** rewrite
- **KILL-18** MF holding changes
- **KILL-19** giveback ratchet
- **KILL-20** stop-forensics entry/stop filters

## RESEARCH PLAN TASKS

- **RP-01** re-score every past and planned candidate (research/findings, open pre-registrations) on deflated Sharpe with the full lifetime trial count, a t > 3 flag and a 50% decay haircut on backtest alpha
- **RP-02** index-sleeve grid: equity share 30–100% x momentum:quality/low-vol split, rest in arbitrage, annual rebalance, after tax in the fund wrapper; best mix per p95 drawdown cap (−25 / −35 / −50%)
- **RP-03** rolling 36-month correlation of the monthly TRIs (Momentum 50, quality / low-vol indices, Midcap 150) and correlations inside the 2008-09, 2018, 2020 and 2024-26 drawdowns
- **RP-08** fund check: AMFI scheme code, inception, AUM, direct-plan expense ratio, tracking difference and tracking error vs TRI for the index funds and two arbitrage funds that feed RP-02
- **RP-20** adopt the index core with arbitrage ballast, weights from the RP-02 frontier (January decision)
- **RP-21** drop the weekly pullback swing system as a capital strategy; keep its code and its record (January decision)
- **RP-22** in-house momentum 0001 and the 70/30 blend become paper challengers only (January decision)
- **RP-23** the company engine (sleeve C, pre-registration 0153) stays on paper; sign 0153 with its kill tests (January decision)
- **RP-24** replace the 35% CAGR aspiration with the mission's after-tax beat (January decision)
- **RP-25** GSM/ASM vetoes on every sleeve now; a pledge-rise veto once a pledge feed exists (January decision)
- **RP-26** the drawdown budget: keep the −25% weekly p95, or move to −35% / −50% (January decision)

RP-20..RP-26 are defined in the owner's project research plan, which is not in the repo. The wording above is the
owner's own summary of 2026-12-03. Options, evidence and recommendations are in `forward/drafts/2027-01/review_dossier.md`.
