# ADR-002: Daily decision cadence; intraday only through resting broker orders

Status: Accepted (2026-12-06)

## Context
v1 measured the intraday strategies against the daily ones:

| Strategy | Timeframe | Result after real costs |
|---|---|---|
| Opening-range day trades | 1-minute | −3% to −6% per trade |
| Same-day tickets | 1-minute | about −32% per ticket |
| Split entry, VWAP reclaim, bounce model | 1–5 minute | all failed in both halves |
| Trend-hold (20-day breakout calls) | daily close | +7.9% at IV 1.15× RV, IS and OOS positive |
| Cheap-vol strangles | daily close, 5-session hold | first live exit +54% (n=2, unproven) |

Intraday direction was a coin flip and spreads consumed the targets. The intraday engine was also the main
operational burden (6.5-hour streaming, monitors, restarts, stale-signal rules). The user is in Singapore:
the US close (16:00 ET) is 05:00 SGT.

## Decision
1. Strategies decide once a day in an end-of-day run (about 15:45–15:55 ET), plus optional scheduled
   checks (e.g. pre-open, midday) — no continuous intraday decision loop.
2. Every exit is a resting broker order placed with the entry: take-profit, stop, or trailing stop.
   The broker watches the tape; our code does not need to.
3. Option chains are still snapshotted several times a day to build the research dataset (ADR-007).
4. The event bus keeps a slot for intraday signals, but nothing is built for it until a daily strategy has
   proven itself with real money.

## Alternatives considered
- Keep the 1-minute engine — no measured edge, highest cost and complexity.
- Weekly cadence — too slow for 2-week options and event timing.

## Consequences
- + Much simpler runtime; fits the user's time zone (decisions while asleep, review in the morning).
- + Fewer data calls; fewer rate-limit failures.
- − Cannot capture fast intraday moves (v1 says they were not capturable after costs anyway).
- − Exit logic is limited to what the broker's order types support; check moomoo trailing-stop support for
  options before relying on it, and fall back to scheduled checks if absent.
