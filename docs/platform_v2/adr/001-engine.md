# ADR-001: Custom event-driven Python core

Status: Accepted (2026-12-06)

## Context
- We trade US equity options through moomoo Singapore. No mainstream engine (NautilusTrader, Lean) has a
  moomoo adapter, so broker integration is custom work in any case.
- Decisions are low frequency (see ADR-002): one run near the close, a handful of orders a day.
- Solo developer building with Claude Code; simplicity and readability beat framework features.
- v1 already has tested components worth porting: real-quote fills and IV solving (`option_quotes.py`),
  listed-strike and expiry snapping, gates and the trailing exit (`harvest.py`), the event radar.
- The open research question (are options priced above/below the moves that follow?) needs YEARS of
  historical option prices. We hold three weeks of our own quotes.

## Decision
1. Build a small event-driven core in Python. All flows pass through one event bus:
   `MarketData → Signal → BookDecision → RiskCheck → Order → Fill → Journal`.
2. Data sources plug in behind one interface with two implementations: `ReplayFeed` (logged quotes from the
   database) and `LiveFeed` (broker). Backtest and live run the SAME strategy, book, risk and fill code.
3. Broker adapters behind one interface; moomoo (OpenD + SDK) first. Paper fills come from an internal
   simulator that buys at the real ask and sells at the real bid.
4. Use QuantConnect (cloud, historical options data) for hypothesis research only. Any rule that survives
   there is re-implemented in the core and re-tested on our own data before use.

## Alternatives considered
- **NautilusTrader** — excellent backtest/live parity and an IBKR adapter, but no moomoo adapter, a steep and
  fast-moving API, and built for higher frequency than we need.
- **Lean (QuantConnect) as the live engine** — best built-in options data, but a C# engine, Docker/cloud
  tie-in and C# brokerage adapters.
- **Keep v1** — the runtime was a chat session; state in CSV; not fixable incrementally.

## Consequences
- + Simple, fully understood, moomoo first, reuses proven code.
- − Backtest/live parity is our responsibility: enforce it with the two-feed design and parity tests that
  replay a live day and compare every decision.
- − We maintain our own order/position bookkeeping; reconcile against the broker daily.
- Revisit if we move the main account to IBKR, go to intraday or higher frequency, or run more than ~10
  strategies at once (NautilusTrader becomes the better core).
