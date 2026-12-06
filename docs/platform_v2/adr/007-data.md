# ADR-007: Postgres journal, logged option chains, real bid/ask only

Status: Accepted (2026-12-06)

## Context
v1 stored the book in a CSV synced through git (state regressed several times after container resets) and
priced most fills with Black-Scholes at realised vol. Model prices made the record look better than real
fills (+$791 model vs −$570 real). Yahoo data was delayed, rate-limited and occasionally wrong.

## Decision
1. **Postgres** is the single source of truth. Core tables: `instruments`, `bars`, `option_snapshots`
   (bid, ask, last, volume, OI, solved IV, spot at quote time), `signals` (including rejected ones and the
   reason), `book_decisions`, `orders`, `fills`, `positions`, `journal`, `proposals` (agent output),
   `config_versions`.
2. Every row that represents a trade carries `book_id`, `strategy`, `config_version` and `price_source`.
3. **Only real bid/ask prices count in the track record.** Buys at the ask, sells at the bid. A
   model-priced row is allowed only for research and is excluded from all performance figures.
4. Option chains for the trading universe are snapshotted several times a day (at least: open+15 min,
   midday, 15:45 ET) — this dataset is the long-term research asset.
5. Market data comes from the broker (moomoo OpenD) first; Yahoo only as a cross-check.
6. Import the v1 history (`quote_log.csv`, `recommendations.csv`) as read-only reference tables.
7. Nightly database backup off the machine.

## Alternatives considered
- CSV/SQLite in git (v1) — regressions and merge conflicts; rejected.
- A time-series database — unnecessary at our volume; Postgres (optionally TimescaleDB later) is enough.

## Consequences
- + Every number on a dashboard is traceable to real quotes.
- − Storage grows with chain snapshots: snapshot the strikes and expiries we trade (±1σ, ≤ 45 days), not
  whole chains.
