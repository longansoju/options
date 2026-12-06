# ADR-008: Evidence gate for every rule change

Status: Accepted (2026-12-06)

## Context
v1's most reliable habit was pre-registered testing; its worst mistakes came from reacting to one trade or
one day (LESSONS §6). With many books and AI agents proposing changes, the temptation to over-fit grows.

## Decision
A rule change (new strategy, new gate, new threshold, new exit) can go live only if:
1. The rule and the adoption criterion were written down BEFORE the test was run (stored in `proposals`).
2. It is tested on real bid/ask data (our snapshots or QuantConnect history) with costs included.
3. It is better in BOTH halves of the sample — and in all thirds where the sample allows.
4. The test is checked for leaks (look-ahead, late fills, survivorship, perfect-hindsight exits).
5. It is not chosen from a sweep of many cutoffs without a correction (report how many variants were tried).
6. The owner approves it, and the config version is bumped.

Never allowed: changing a rule because of one losing trade or day; dropping a gate because a few blocked
signals would have won; adopting a result that only holds in one regime (e.g. one month's trend).

## Consequences
- + Protects the track record from curve-fitting.
- − Slower iteration; some genuine improvements will wait for more data. Accepted.
