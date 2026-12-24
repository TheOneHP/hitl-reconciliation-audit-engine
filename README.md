# HITL Reconciliation & Immutable Audit Engine

[![CI](https://github.com/TheOneHP/hitl-reconciliation-audit-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/TheOneHP/hitl-reconciliation-audit-engine/actions/workflows/ci.yml)

A deterministic **FastAPI** engine for `1:1`, `1:N`, and `N:1` financial reconciliation with **Human-in-the-Loop (HITL)** approval gating, exact `Decimal` arithmetic, a **SHA-256 hash-chained audit trail**, and pluggable export adapters.

## Architecture

```text
Source & Target Ledger Entries (str / Decimal only — float rejected)
  │
  ▼
1. Deterministic Matching Engine (app/reconciler.py)
   ├─ 1:1 exact / within-tolerance matches
   ├─ 1:N split matches (1 source -> N targets)
   └─ N:1 aggregated matches (N sources -> 1 target)
  │
  ▼
2. Human-in-the-Loop (HITL) Review Gate (app/service.py)
   └─ Proposals remain pending_review until explicitly approved or rejected
  │
  ▼
3. Pluggable Export Adapters + Integrity Manifest (app/adapters.py)
   ├─ CanonicalCSVAdapter (sorted UTF-8 CSV + SHA-256)
   └─ ManifestZipAdapter (reconciled.csv + reconciled.json + MANIFEST.json)
  │
  ▼
4. Immutable Audit Hash Chain (app/audit.py)
   └─ Append-only SHA-256 chain per tenant_id with /verify endpoint
```

## Run in 1 Command

```bash
docker compose up --build
```

Swagger UI: `http://127.0.0.1:8000/docs`

Or run locally without Docker:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/uvicorn app.main:app --port 8000
```

## Trade-offs & Design Decisions

- **Strict `Decimal` boundary vs. `float`:** Rejecting `float` inputs with `TypeError` at the schema boundary prevents binary floating-point rounding drift (`0.1 + 0.2 != 0.3`) across multi-entry aggregations (see [ADR-0001](docs/adr/0001-deterministic-decimal-and-sha256-audit-chain.md)).
- **Bounded `1:N` / `N:1` search (`max_group_size=3`) vs. unbounded subset-sum:** Keeps matching latency predictable in synchronous API calls instead of risking exponential blowup; larger batch settlements can be routed to an async solver worker.
- **In-memory append-only hash chain vs. WORM DB:** Keeps the core engine self-contained and fast to audit; in production, `AuditChain` maps directly to an append-only PostgreSQL table with row-level triggers or S3 Object Lock.

## Test Status

- **CI:** Passing on `main` (`ruff check .` + `pytest -v` — **4/4 tests passing**, covering `Decimal` rounding, `1:1`/`1:N`/`N:1` matching, HITL gating, hash-chain tamper detection, and ZIP `MANIFEST.json` verification).
- Run locally:

```bash
.venv/bin/ruff check . && .venv/bin/pytest -v
```

## Author

**Hiago Pereira** — Applied AI & Solutions Engineer  
[LinkedIn](https://www.linkedin.com/in/hiago-pereira-dev) · [Website](https://thpsystems.com.br)
