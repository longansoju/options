# ADR-005: AI agents never place orders on real money

Status: Accepted (2026-12-06)

## Context
v1 tested LLM-style and model-based direction forecasts repeatedly; none beat a coin flip (LESSONS §1).
Open-source multi-agent trading frameworks (e.g. TradingAgents) let LLM debates decide trades; their own
authors label them research-only. LLMs are strong at research, verification, monitoring and explanation,
and weak at consistent, auditable decisions under uncertainty.

## Decision
1. Only the deterministic core (strategy rules + risk service) can create live or broker-paper orders.
2. AI agents (research, event verification, data quality, review, book agents, allocator, operator) write
   **proposals and reports** to the database. They have no order permissions and no write access to live
   configs.
3. Change flow: agent proposal → owner approval → new versioned config → evidence gate (ADR-008) →
   deploy.
4. Exception: the `ai_discretionary` book (ADR-004) lets an LLM choose trades, in the internal paper
   simulator only. It can be promoted only through the same ADR-003/ADR-004 gates as any rule-based book.
5. The broker API key used by the platform is trade-only (no withdrawals); the operator agent's tools are
   read-only.

## Alternatives considered
- LLM as the decision-maker (TradingAgents style) — no evidence of edge; non-deterministic; hard to audit.
- No AI at all — loses the real value: research speed, verification, monitoring, explanation.

## Consequences
- + Every live decision is reproducible from code + config + data.
- + Agent mistakes cannot lose money directly.
- − Slower to change rules (by design).
