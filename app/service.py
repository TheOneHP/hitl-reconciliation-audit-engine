"""Core orchestration service for HITL reconciliation, batch sealing, and audit."""

from __future__ import annotations

from collections import defaultdict
from threading import Lock

from app.adapters import CanonicalCSVAdapter, ExportAdapter, ManifestZipAdapter
from app.audit import AuditChain
from app.money import sum_money
from app.reconciler import suggest_matches
from app.schemas import (
    AuditVerifyResponse,
    MatchProposal,
    ReviewDecisionRequest,
    SealBatchRequest,
    SealedBatchResponse,
    SuggestRequest,
    SuggestResponse,
)


class ReconciliationError(ValueError):
    """Raised on invalid proposal state transitions or missing entities."""


class ReconciliationService:
    """Tenant-isolated reconciliation orchestrator with HITL gating."""

    def __init__(self, audit_chain: AuditChain | None = None) -> None:
        self.audit = audit_chain or AuditChain()
        self._lock = Lock()
        self._proposals: dict[str, dict[str, MatchProposal]] = defaultdict(dict)
        self._adapters: dict[str, ExportAdapter] = {
            "csv": CanonicalCSVAdapter(),
            "zip": ManifestZipAdapter(),
        }

    def suggest(self, req: SuggestRequest) -> SuggestResponse:
        proposals, unmatched_sources, unmatched_targets = suggest_matches(
            tenant_id=req.tenant_id,
            sources=req.sources,
            targets=req.targets,
            tolerance=req.tolerance,
        )
        with self._lock:
            for prop in proposals:
                self._proposals[req.tenant_id][prop.proposal_id] = prop

        self.audit.append(
            req.tenant_id,
            "proposals_suggested",
            {
                "proposal_count": len(proposals),
                "unmatched_sources": len(unmatched_sources),
                "unmatched_targets": len(unmatched_targets),
            },
        )
        return SuggestResponse(
            tenant_id=req.tenant_id,
            proposals=proposals,
            unmatched_source_ids=unmatched_sources,
            unmatched_target_ids=unmatched_targets,
        )

    def review(self, req: ReviewDecisionRequest) -> MatchProposal:
        with self._lock:
            tenant_props = self._proposals.get(req.tenant_id, {})
            prop = tenant_props.get(req.proposal_id)
            if prop is None:
                raise ReconciliationError(
                    f"Proposal '{req.proposal_id}' not found for tenant '{req.tenant_id}'."
                )
            updated = prop.model_copy(
                update={
                    "status": req.decision,
                    "reviewer_id": req.reviewer_id,
                    "review_note": req.note,
                }
            )
            tenant_props[req.proposal_id] = updated

        self.audit.append(
            req.tenant_id,
            f"proposal_{req.decision}",
            {
                "proposal_id": req.proposal_id,
                "reviewer_id": req.reviewer_id,
                "note": req.note or "",
            },
        )
        return updated

    def seal_batch(self, req: SealBatchRequest) -> tuple[SealedBatchResponse, bytes]:
        with self._lock:
            tenant_props = self._proposals.get(req.tenant_id, {})
            approved = [p for p in tenant_props.values() if p.status == "approved"]

        if not approved:
            raise ReconciliationError(
                f"No human-approved proposals available to seal for tenant '{req.tenant_id}'."
            )

        adapter = self._adapters.get(req.adapter)
        if adapter is None:
            raise ReconciliationError(f"Unsupported export adapter: {req.adapter}")

        payload_bytes, file_hashes, manifest_sha256 = adapter.export(req.batch_id, approved)
        total_amount = sum_money(p.source_total for p in approved)

        self.audit.append(
            req.tenant_id,
            "batch_sealed",
            {
                "batch_id": req.batch_id,
                "adapter": req.adapter,
                "approved_count": len(approved),
                "total_reconciled_amount": str(total_amount),
                "manifest_sha256": manifest_sha256,
                "sealed_by": req.sealed_by,
            },
        )

        response = SealedBatchResponse(
            batch_id=req.batch_id,
            tenant_id=req.tenant_id,
            adapter=req.adapter,
            approved_count=len(approved),
            total_reconciled_amount=total_amount,
            file_hashes=file_hashes,
            manifest_sha256=manifest_sha256,
            payload_size_bytes=len(payload_bytes),
        )
        return response, payload_bytes

    def verify_audit(self, tenant_id: str) -> AuditVerifyResponse:
        valid, count, error = self.audit.verify(tenant_id)
        return AuditVerifyResponse(
            tenant_id=tenant_id,
            valid=valid,
            event_count=count,
            error=error,
        )
