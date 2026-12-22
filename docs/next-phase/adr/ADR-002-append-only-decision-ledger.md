# ADR-002: Append-only decision ledger; incident state is computed from it

**Status:** proposed (awaiting sponsor approval)  
**Date:** 2026-12-22

## Context
Today, resubmitting an incident overwrites the earlier justification and decision comment (gap G2). The sponsor requires a complete, never-overwritten history with actor and timestamp.

## Decision
Each incident is an append-only list of ledger entries with a SHA-256 hash chain. The current state is computed from the entries. No API updates or deletes entries. In production, the database enforces insert-only access, and entries are exported to write-once storage.

## Consequences
The full history is always available, and tampering is detectable. State reads need a projection or cache. Existing `Incident` fields become derived values.
