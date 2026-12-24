"""FastAPI HTTP entrypoint for the HITL Reconciliation & Audit Engine."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, status

from app.schemas import (
    AuditVerifyResponse,
    MatchProposal,
    ReviewDecisionRequest,
    SealBatchRequest,
    SealedBatchResponse,
    SuggestRequest,
    SuggestResponse,
)
from app.service import ReconciliationError, ReconciliationService


def create_app(service: ReconciliationService | None = None) -> FastAPI:
    svc = service or ReconciliationService()

    app = FastAPI(
        title="HITL Reconciliation & Immutable Audit Engine",
        version="1.0.0",
        description=(
            "Deterministic 1:1, 1:N, and N:1 financial reconciliation engine with "
            "Human-in-the-Loop (HITL) approval, SHA-256 hash-chained audit logs, "
            "and pluggable export adapters."
        ),
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/reconcile/suggest", response_model=SuggestResponse)
    def suggest(req: SuggestRequest) -> SuggestResponse:
        return svc.suggest(req)

    @app.post("/v1/reconcile/review", response_model=MatchProposal)
    def review(req: ReviewDecisionRequest) -> MatchProposal:
        try:
            return svc.review(req)
        except ReconciliationError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

    @app.post("/v1/batches/seal", response_model=SealedBatchResponse)
    def seal_batch(req: SealBatchRequest) -> SealedBatchResponse:
        try:
            response, _ = svc.seal_batch(req)
            return response
        except ReconciliationError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

    @app.get("/v1/audit/{tenant_id}/verify", response_model=AuditVerifyResponse)
    def verify_audit(tenant_id: str) -> AuditVerifyResponse:
        return svc.verify_audit(tenant_id)

    return app


app = create_app()
