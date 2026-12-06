# ADR-003: Success means consistent monthly profits, measured by fixed criteria

Status: Accepted (2026-12-06)

## Context
The owner's goal: "the core should always be consistent trades that result in monthly profits."
Consistency is an outcome, not a feature, so it must be defined as measurable acceptance criteria.
v1's long-premium strategies were inherently lumpy (many small losses, rare large wins), and v1 judged
strategies on average return per trade, which hid month-to-month swings.

v1 data also points to where consistency may come from: short-dated options were priced at 1.2–1.6× the
moves that followed (LESSONS §5) — buyers overpay, so defined-risk SELLERS collect that premium.

## Decision
A strategy or book is "working" only when ALL of these hold on real bid/ask fills:

| Criterion | Threshold |
|---|---|
| Positive months | ≥ 70% over the last 12 months (≥ 8 of 12; at least 6 months of data before judging) |
| Maximum drawdown | ≤ 15% of the book's capital (target ≤ 10%) |
| Expectancy | positive after real costs, in both halves of the sample |
| Tail | no single month's loss larger than the two best months' gains combined |
| Sample | ≥ 50 closed trades |

Every review, dashboard and promotion decision (ADR-004) reports these five numbers first.
First research hypothesis for v2: defined-risk premium selling (credit spreads / iron condors) on
short-dated options, tested on historical chains (QuantConnect) before any paper trading.

## Alternatives considered
- Maximise total return — rewards lumpy, fat-tailed strategies the owner does not want.
- Sharpe ratio alone — useful, reported, but less intuitive than "positive months".

## Consequences
- + Clear, pre-agreed bar; stops "one good month" from being mistaken for an edge.
- − Premium selling has rare large losses: defined risk (spreads, never naked) and per-trade caps are
  mandatory; requires options-spread approval on the broker account.
- − Long-premium strategies may never meet the 70% criterion even if profitable; they can still run as a
  small satellite book if the owner accepts the volatility.
