# Architecture Decision Records — trading platform v2

One file per hard-to-undo decision. Never delete an ADR: to change a decision, write a new one that
supersedes it and mark the old one `Superseded by ADR-xxx`.

| ADR | Decision | Status |
|---|---|---|
| [001](001-engine.md) | Custom event-driven Python core; moomoo adapter first; QuantConnect for options research | Accepted |
| [002](002-cadence.md) | Daily decision cadence; intraday exits via resting broker orders only | Accepted |
| [003](003-success-criteria.md) | Success = monthly consistency criteria, not headline return | Accepted |
| [004](004-multi-book.md) | Multi-book architecture: each agent is a book config on the shared core | Accepted |
| [005](005-ai-never-orders.md) | AI agents never place orders; they propose, humans approve | Accepted |
| [006](006-build-vs-run.md) | Two agent layers: build crew on the desktop, platform runs as a service | Accepted |
| [007](007-data.md) | Postgres journal; log option chains; real bid/ask only in the record | Accepted |
| [008](008-evidence-gate.md) | Evidence gate for every rule change | Accepted |

Template:

```markdown
# ADR-NNN: Title
Status: Proposed | Accepted | Superseded by ADR-xxx (date)
## Context
## Decision
## Alternatives considered
## Consequences
```
