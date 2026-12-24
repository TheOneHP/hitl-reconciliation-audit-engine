"""Pydantic v2 contracts for reconciliation, HITL review, audit, and batch sealing."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.money import to_decimal


class LedgerEntry(BaseModel):
    """Single entry from a source ledger (e.g., ERP) or target statement (e.g., bank)."""

    entry_id: str = Field(..., min_length=1, max_length=64)
    amount: Decimal = Field(..., description="Exact monetary amount (string or Decimal)")
    currency: str = Field(default="BRL", min_length=3, max_length=3)
    reference: str = Field(default="", max_length=256)

    @field_validator("amount", mode="before")
    @classmethod
    def _validate_amount(cls, v: object) -> Decimal:
        if isinstance(v, (str, int, Decimal)):
            return to_decimal(v)
        raise TypeError("amount must be a string, int, or Decimal (never float)")


class SuggestRequest(BaseModel):
    tenant_id: str = Field(..., min_length=1, max_length=64)
    sources: list[LedgerEntry] = Field(..., min_length=1)
    targets: list[LedgerEntry] = Field(..., min_length=1)
    tolerance: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))

    @field_validator("tolerance", mode="before")
    @classmethod
    def _validate_tolerance(cls, v: object) -> Decimal:
        if isinstance(v, (str, int, Decimal)):
            return to_decimal(v)
        raise TypeError("tolerance must be a string, int, or Decimal (never float)")


class MatchProposal(BaseModel):
    proposal_id: str
    tenant_id: str
    match_type: Literal["1:1", "1:N", "N:1"]
    currency: str
    source_ids: list[str]
    target_ids: list[str]
    source_total: Decimal
    target_total: Decimal
    delta: Decimal
    status: Literal["pending_review", "approved", "rejected"] = "pending_review"
    reviewer_id: str | None = None
    review_note: str | None = None


class SuggestResponse(BaseModel):
    tenant_id: str
    proposals: list[MatchProposal]
    unmatched_source_ids: list[str]
    unmatched_target_ids: list[str]


class ReviewDecisionRequest(BaseModel):
    tenant_id: str = Field(..., min_length=1, max_length=64)
    proposal_id: str = Field(..., min_length=1, max_length=64)
    decision: Literal["approved", "rejected"]
    reviewer_id: str = Field(..., min_length=1, max_length=64)
    note: str | None = Field(default=None, max_length=500)


class SealBatchRequest(BaseModel):
    tenant_id: str = Field(..., min_length=1, max_length=64)
    batch_id: str = Field(..., min_length=1, max_length=64)
    adapter: Literal["csv", "zip"] = "zip"
    sealed_by: str = Field(..., min_length=1, max_length=64)


class SealedBatchResponse(BaseModel):
    batch_id: str
    tenant_id: str
    adapter: str
    approved_count: int
    total_reconciled_amount: Decimal
    file_hashes: dict[str, str]
    manifest_sha256: str
    payload_size_bytes: int


class AuditEvent(BaseModel):
    sequence: int
    tenant_id: str
    action: str
    payload: dict[str, object]
    prev_hash: str
    event_hash: str


class AuditVerifyResponse(BaseModel):
    tenant_id: str
    valid: bool
    event_count: int
    error: str | None = None
