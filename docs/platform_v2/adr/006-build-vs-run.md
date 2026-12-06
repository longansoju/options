# ADR-006: Two agent layers — build crew on the desktop, platform runs as a service

Status: Accepted (2026-12-06)

## Context
In v1 the trading system ran INSIDE a Claude chat session: containers reset, monitors expired every 30
minutes, scheduled starts arrived late, engines were restarted by hand. Development and runtime were the
same thing.

## Decision
1. **Layer A — build crew (development time).** Claude Code on the owner's desktop (desktop app or CLI,
   with plan mode). For parallel work, a first-mate pattern (one manager agent, worker agents in separate
   git worktrees, e.g. `firstmate`) once there are 3+ independent workstreams. Output: code merged into
   one GitHub repo.
2. **Layer B — the platform (runtime).** Ordinary software running as services on an always-on machine
   (home PC/Mac mini first, a Singapore-region VPS later): Docker Compose with the core, Postgres, the broker
   gateway (moomoo OpenD), the scheduler and Telegram alerts. Runtime AI agents call the Claude API with an
   API key; they never depend on a chat session.
3. Deploy flow: build and test on the desktop → push to GitHub → the server pulls and restarts.
4. Claude Code on the server is for read-only troubleshooting only; no editing of live code there.
5. Scheduling uses a real scheduler (Prefect, Dagster or cron + systemd) with retries and alerting on
   failure — not chat-session triggers.

## Alternatives considered
- Run everything in a cloud chat session (v1) — unreliable; rejected.
- Develop directly on the VPS — mixes AI tooling with live broker access; no safe place to break things.

## Consequences
- + The platform keeps running whether or not any chat is open.
- + Clear separation of development and production.
- − Requires basic ops: backups, restarts, server security (SSH keys only, secrets in `.env` on the server).
