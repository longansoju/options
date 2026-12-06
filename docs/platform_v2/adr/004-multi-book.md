# ADR-004: Multi-book architecture — each agent is a book on the shared core

Status: Accepted (2026-12-06)

## Context
The owner wants several AI agents paper trading at once with different risk appetites and strategies, and
a way to compare them. v1 already separated `book` (real / paper / watch) and `strategy`, but as columns in
one CSV with one shared bankroll.

## Decision
1. Add a **Book layer** between strategies and risk:
   `Strategy library (signals) → Book (decides take/skip/size) → Risk (per-book + global limits) → Execution`.
2. A book is a config file, not code:
   ```yaml
   id: balanced
   capital: 10000
   strategies: [trendhold, volstrangle]
   risk_per_trade: 0.05        # of book equity
   max_open: 3
   max_drawdown_kill: 0.15     # pause the book automatically
   mode: paper                 # paper | broker_paper | live
   ```
3. Signals are shared; decisions are per book. The same signal may be taken by one book and skipped by
   another.
4. Initial books: `conservative` (defined-risk premium selling), `balanced` (trend-hold + cheap-vol
   strangles), `aggressive` (short-dated tickets, small size), `ai_discretionary` (an LLM chooses trades —
   paper only, sandboxed; see ADR-005).
5. Each book has a **book agent** that reviews its own results and proposes config changes, and one
   **allocator agent** that ranks books monthly against ADR-003 and recommends capital shifts. Proposals
   need owner approval.
6. Paper books run on the internal simulator (real bid/ask). Only a book being promoted moves to the
   broker's paper account, then to small live money.
7. Promotion: `paper` → meets ADR-003 for ≥ 3 months → `broker_paper` (≥ 1 month, fills match the
   simulator) → `live` at 10–20% of target size with a hard monthly loss cap.

## Alternatives considered
- One agent per strategy with its own engine — duplicates risk and execution code; impossible to compare.
- A single shared bankroll (v1) — strategies starve or crowd each other; results are not attributable.

## Consequences
- + Adding an agent = adding a config; every result is attributable to a book (`book_id` on every row).
- + A leaderboard gives honest evidence on whether AI judgement (book D) beats rules.
- − Global risk must still cap total exposure across books (correlated books can all lose together).
- − More books = more multiple-comparison risk: judge promotions on ADR-003 over months, not weeks.
