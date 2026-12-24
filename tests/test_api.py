"""End-to-end FastAPI endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_and_full_reconciliation_flow() -> None:
    client = TestClient(create_app())

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    suggest = client.post(
        "/v1/reconcile/suggest",
        json={
            "tenant_id": "acme-corp",
            "sources": [{"entry_id": "inv-001", "amount": "250.00"}],
            "targets": [{"entry_id": "bank-001", "amount": "250.00"}],
        },
    )
    assert suggest.status_code == 200
    proposal_id = suggest.json()["proposals"][0]["proposal_id"]

    review = client.post(
        "/v1/reconcile/review",
        json={
            "tenant_id": "acme-corp",
            "proposal_id": proposal_id,
            "decision": "approved",
            "reviewer_id": "analyst-1",
            "note": "Exact match verified",
        },
    )
    assert review.status_code == 200
    assert review.json()["status"] == "approved"

    seal = client.post(
        "/v1/batches/seal",
        json={
            "tenant_id": "acme-corp",
            "batch_id": "close-2026-12",
            "adapter": "csv",
            "sealed_by": "cfo-1",
        },
    )
    assert seal.status_code == 200
    assert seal.json()["approved_count"] == 1
    assert seal.json()["manifest_sha256"]

    verify = client.get("/v1/audit/acme-corp/verify")
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    assert verify.json()["event_count"] == 3
