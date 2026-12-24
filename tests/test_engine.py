"""Unit and integration tests for reconciliation, HITL, hash chain, and adapters."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from decimal import Decimal

import pytest

from app.money import sum_money, to_decimal
from app.schemas import (
    LedgerEntry,
    ReviewDecisionRequest,
    SealBatchRequest,
    SuggestRequest,
)
from app.service import ReconciliationError, ReconciliationService


def test_decimal_money_rejects_float_and_rounds_half_up() -> None:
    with pytest.raises(TypeError):
        to_decimal(10.5)  # type: ignore[arg-type]

    assert to_decimal("10.005") == Decimal("10.01")
    assert sum_money([to_decimal("0.10"), to_decimal("0.20")]) == Decimal("0.30")


def test_1_to_1_1_to_n_and_n_to_1_matching_with_hitl_gating() -> None:
    svc = ReconciliationService()
    res = svc.suggest(
        SuggestRequest(
            tenant_id="acme-finance",
            sources=[
                LedgerEntry(entry_id="src-1", amount="100.00", reference="Invoice A"),
                LedgerEntry(entry_id="src-2", amount="150.00", reference="Split payout"),
                LedgerEntry(entry_id="src-3", amount="40.00", reference="Part 1"),
                LedgerEntry(entry_id="src-4", amount="60.00", reference="Part 2"),
                LedgerEntry(entry_id="src-unmatched", amount="999.00"),
            ],
            targets=[
                LedgerEntry(entry_id="tgt-1", amount="100.00"),
                LedgerEntry(entry_id="tgt-2a", amount="70.00"),
                LedgerEntry(entry_id="tgt-2b", amount="80.00"),
                LedgerEntry(entry_id="tgt-3", amount="100.00"),
            ],
        )
    )

    by_type = {p.match_type: p for p in res.proposals}
    assert set(by_type.keys()) == {"1:1", "1:N", "N:1"}
    assert by_type["1:1"].source_ids == ["src-1"]
    assert by_type["1:N"].target_ids == ["tgt-2a", "tgt-2b"]
    assert by_type["N:1"].source_ids == ["src-3", "src-4"]
    assert res.unmatched_source_ids == ["src-unmatched"]
    assert res.unmatched_target_ids == []

    # Cannot seal before human approval
    with pytest.raises(ReconciliationError):
        svc.seal_batch(
            SealBatchRequest(
                tenant_id="acme-finance",
                batch_id="batch-2026-01",
                adapter="zip",
                sealed_by="controller-1",
            )
        )

    # Approve 1:1 and 1:N, reject N:1
    svc.review(
        ReviewDecisionRequest(
            tenant_id="acme-finance",
            proposal_id=by_type["1:1"].proposal_id,
            decision="approved",
            reviewer_id="auditor-1",
        )
    )
    svc.review(
        ReviewDecisionRequest(
            tenant_id="acme-finance",
            proposal_id=by_type["1:N"].proposal_id,
            decision="approved",
            reviewer_id="auditor-1",
        )
    )
    svc.review(
        ReviewDecisionRequest(
            tenant_id="acme-finance",
            proposal_id=by_type["N:1"].proposal_id,
            decision="rejected",
            reviewer_id="auditor-1",
            note="Wait for bank confirmation",
        )
    )

    sealed, zip_bytes = svc.seal_batch(
        SealBatchRequest(
            tenant_id="acme-finance",
            batch_id="batch-2026-01",
            adapter="zip",
            sealed_by="controller-1",
        )
    )
    assert sealed.approved_count == 2
    assert sealed.total_reconciled_amount == Decimal("250.00")

    # Verify ZIP contents and MANIFEST.json hashes
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        manifest = json.loads(zf.read("MANIFEST.json").decode("utf-8"))
        assert manifest["manifest_sha256"] == sealed.manifest_sha256
        for fname, expected_hash in manifest["file_hashes"].items():
            actual_hash = hashlib.sha256(zf.read(fname)).hexdigest()
            assert actual_hash == expected_hash


def test_audit_hash_chain_detects_tampering() -> None:
    svc = ReconciliationService()
    svc.suggest(
        SuggestRequest(
            tenant_id="tenant-sec",
            sources=[LedgerEntry(entry_id="s1", amount="50.00")],
            targets=[LedgerEntry(entry_id="t1", amount="50.00")],
        )
    )
    ok_res = svc.verify_audit("tenant-sec")
    assert ok_res.valid is True
    assert ok_res.event_count == 1

    # Tamper directly with the stored event payload
    svc.audit._events["tenant-sec"][0].payload["proposal_count"] = 999
    tampered_res = svc.verify_audit("tenant-sec")
    assert tampered_res.valid is False
    assert tampered_res.error is not None
