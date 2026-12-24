"""Deterministic 1:1, 1:N, and N:1 reconciliation engine with HITL state transitions."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from itertools import combinations

from app.money import sum_money
from app.schemas import LedgerEntry, MatchProposal


def _proposal_id(
    tenant_id: str,
    match_type: str,
    source_ids: list[str],
    target_ids: list[str],
) -> str:
    raw = f"{tenant_id}|{match_type}|{','.join(source_ids)}|{','.join(target_ids)}"
    return f"prop_{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:12]}"


def suggest_matches(
    *,
    tenant_id: str,
    sources: list[LedgerEntry],
    targets: list[LedgerEntry],
    tolerance: Decimal = Decimal("0.00"),
    max_group_size: int = 3,
) -> tuple[list[MatchProposal], list[str], list[str]]:
    """Generate deterministic 1:1, 1:N, and N:1 match proposals awaiting HITL review."""
    used_sources: set[str] = set()
    used_targets: set[str] = set()
    proposals: list[MatchProposal] = []

    sorted_sources = sorted(sources, key=lambda e: e.entry_id)
    sorted_targets = sorted(targets, key=lambda e: e.entry_id)

    # 1. Exact / within-tolerance 1:1 matches
    for src in sorted_sources:
        if src.entry_id in used_sources:
            continue
        for tgt in sorted_targets:
            if tgt.entry_id in used_targets or tgt.currency != src.currency:
                continue
            delta = abs(src.amount - tgt.amount)
            if delta <= tolerance:
                proposals.append(
                    MatchProposal(
                        proposal_id=_proposal_id(tenant_id, "1:1", [src.entry_id], [tgt.entry_id]),
                        tenant_id=tenant_id,
                        match_type="1:1",
                        currency=src.currency,
                        source_ids=[src.entry_id],
                        target_ids=[tgt.entry_id],
                        source_total=src.amount,
                        target_total=tgt.amount,
                        delta=delta,
                    )
                )
                used_sources.add(src.entry_id)
                used_targets.add(tgt.entry_id)
                break

    # 2. 1:N matches (one source equals sum of 2..max_group_size targets)
    for src in sorted_sources:
        if src.entry_id in used_sources:
            continue
        avail_targets = [
            t
            for t in sorted_targets
            if t.entry_id not in used_targets and t.currency == src.currency
        ]
        matched = False
        for size in range(2, min(max_group_size, len(avail_targets)) + 1):
            for combo in combinations(avail_targets, size):
                target_sum = sum_money(t.amount for t in combo)
                delta = abs(src.amount - target_sum)
                if delta <= tolerance:
                    t_ids = [t.entry_id for t in combo]
                    proposals.append(
                        MatchProposal(
                            proposal_id=_proposal_id(tenant_id, "1:N", [src.entry_id], t_ids),
                            tenant_id=tenant_id,
                            match_type="1:N",
                            currency=src.currency,
                            source_ids=[src.entry_id],
                            target_ids=t_ids,
                            source_total=src.amount,
                            target_total=target_sum,
                            delta=delta,
                        )
                    )
                    used_sources.add(src.entry_id)
                    used_targets.update(t_ids)
                    matched = True
                    break
            if matched:
                break

    # 3. N:1 matches (sum of 2..max_group_size sources equals one target)
    for tgt in sorted_targets:
        if tgt.entry_id in used_targets:
            continue
        avail_sources = [
            s
            for s in sorted_sources
            if s.entry_id not in used_sources and s.currency == tgt.currency
        ]
        matched = False
        for size in range(2, min(max_group_size, len(avail_sources)) + 1):
            for combo in combinations(avail_sources, size):
                source_sum = sum_money(s.amount for s in combo)
                delta = abs(source_sum - tgt.amount)
                if delta <= tolerance:
                    s_ids = [s.entry_id for s in combo]
                    proposals.append(
                        MatchProposal(
                            proposal_id=_proposal_id(tenant_id, "N:1", s_ids, [tgt.entry_id]),
                            tenant_id=tenant_id,
                            match_type="N:1",
                            currency=tgt.currency,
                            source_ids=s_ids,
                            target_ids=[tgt.entry_id],
                            source_total=source_sum,
                            target_total=tgt.amount,
                            delta=delta,
                        )
                    )
                    used_sources.update(s_ids)
                    used_targets.add(tgt.entry_id)
                    matched = True
                    break
            if matched:
                break

    unmatched_sources = [s.entry_id for s in sorted_sources if s.entry_id not in used_sources]
    unmatched_targets = [t.entry_id for t in sorted_targets if t.entry_id not in used_targets]
    return proposals, unmatched_sources, unmatched_targets
