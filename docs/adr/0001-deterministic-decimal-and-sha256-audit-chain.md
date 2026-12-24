# ADR-0001: Exact Decimal Arithmetic & SHA-256 Hash-Chained Audit Trail

## Status
Accepted

## Context
Financial and accounting reconciliation pipelines often suffer from two silent failure modes:
1. Binary floating-point drift (`0.1 + 0.2 != 0.3`), which causes false-positive mismatches or penny-rounding leaks.
2. Unreviewed automated matching and mutable logs, which fail external audits when a discrepancy is questioned months later.

## Decision
1. **Strict `Decimal` Boundary:** All monetary inputs are validated as `str`, `int`, or `Decimal` and quantized to `0.01` using `ROUND_HALF_UP`. `float` inputs are rejected with `TypeError`.
2. **Human-in-the-Loop (HITL) Gating:** Deterministic `1:1`, `1:N`, and `N:1` matching only generates `pending_review` proposals. Batch sealing strictly requires explicit human approval.
3. **Immutable Audit Chain & Manifest:** Every state transition appends an event to a tenant-scoped SHA-256 hash chain (`prev_hash + canonical_json(payload)`), and batch exports include a `MANIFEST.json` with per-file SHA-256 digests.

## Consequences
- Every sealed batch is reproducibly verifiable offline via `MANIFEST.json`.
- Any post-hoc modification of audit events breaks the hash chain and is immediately detected by `GET /v1/audit/{tenant_id}/verify`.
