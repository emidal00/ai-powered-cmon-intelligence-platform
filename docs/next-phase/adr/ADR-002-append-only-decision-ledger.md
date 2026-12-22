# ADR-002: Append-only decision ledger; incident state is computed from it

**Status:** accepted by the sponsor (decision 4: append-only history is mandatory), **amended** by sponsor correction (a). This is subject to independent BA and QA review.  
**Date:** 2026-12-22 (v1); amended 2026-12-22 (v2)

## Context
Today, resubmitting an incident overwrites the earlier justification and decision comment (gap G2). The sponsor requires every recommendation, override reason, return comment and approval to be preserved. The sponsor also corrected v1: a checksum chain alone does not make an audit trail tamper-proof.

## Decision
- Each incident's history is an append-only list of ledger entries. The current state is computed from the entries. No API updates or deletes entries.
- There is one SHA-256 hash chain **per country** (segregation at the audit layer). Every entry carries its country.
- The chain is described as **tamper-evident**, never tamper-proof.
- Production adds independent protection: an insert-only writer identity with no update or delete rights for anyone; separation of duties; independent copies to the SIEM and to write-once storage owned by Security; hourly external anchoring of chain heads; and an independent verification job (production-readiness.md section 2).

## Consequences
The full history is always available. Tampering is detectable back to the last external anchor. State reads need a projection. Existing `Incident` fields become derived values. Residual risk: collusion across the ledger writer, every anchor target and the verifier. This is documented and not eliminated.
