# HITL Reconciliation & Immutable Audit Engine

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

## Key Features

- **Zero Floating-Point Drift:** Rejects `float` inputs at the schema boundary and enforces `Decimal("0.01")` (`ROUND_HALF_UP`) everywhere (see [ADR-0001](docs/adr/0001-deterministic-decimal-and-sha256-audit-chain.md)).
- **1:1, 1:N, and N:1 Matching:** Handles split payouts and batched settlements deterministically.
- **Human-in-the-Loop (HITL) Governance:** Automated matching only *proposes*; sealing a batch is blocked until a human reviewer approves proposals.
- **Tamper-Evident Audit Trail:** Every suggestion, review decision, and batch seal is linked by SHA-256 (`prev_hash` -> `event_hash`) and verifiable via API.
- **Cryptographic Batch Manifests:** Exported ZIP/CSV artifacts include per-file SHA-256 digests and a root `manifest_sha256`.

## Quickstart

### Local (Python 3.12+)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

uvicorn app.main:app --reload --port 8000
```

Interactive Swagger docs: `http://127.0.0.1:8000/docs`

### Docker Compose

```bash
docker compose up -d --build
```

## API Workflow Example

```bash
# 1. Suggest matches
curl -s http://127.0.0.1:8000/v1/reconcile/suggest \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id": "acme-finance",
    "sources": [{"entry_id": "inv-001", "amount": "250.00"}],
    "targets": [{"entry_id": "bank-001", "amount": "250.00"}]
  }'

# 2. Approve proposal (HITL)
curl -s http://127.0.0.1:8000/v1/reconcile/review \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id": "acme-finance",
    "proposal_id": "<proposal_id>",
    "decision": "approved",
    "reviewer_id": "analyst-1"
  }'

# 3. Seal batch & generate SHA-256 manifest
curl -s http://127.0.0.1:8000/v1/batches/seal \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id": "acme-finance",
    "batch_id": "close-2026-12",
    "adapter": "zip",
    "sealed_by": "controller-1"
  }'

# 4. Verify immutable audit chain
curl -s http://127.0.0.1:8000/v1/audit/acme-finance/verify
```

## Running Tests & Lint

```bash
ruff check .
pytest -v
```

## Author

**Hiago Pereira** — Applied AI & Solutions Engineer  
[LinkedIn](https://www.linkedin.com/in/hiago-pereira-dev) · [Website](https://thpsystems.com.br)
