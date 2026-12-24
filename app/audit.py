"""Immutable SHA-256 hash-chained audit trail and batch integrity manifests."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from threading import Lock

from app.schemas import AuditEvent

GENESIS_HASH = "0" * 64


def canonical_json(data: object) -> str:
    """Serialize data deterministically for cryptographic hashing."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)


def compute_event_hash(
    *,
    sequence: int,
    tenant_id: str,
    action: str,
    payload: dict[str, object],
    prev_hash: str,
) -> str:
    body = canonical_json(
        {
            "sequence": sequence,
            "tenant_id": tenant_id,
            "action": action,
            "payload": payload,
            "prev_hash": prev_hash,
        }
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def build_manifest(files: dict[str, bytes]) -> tuple[dict[str, str], str]:
    """Compute per-file SHA-256 hashes and a root manifest SHA-256."""
    file_hashes = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in sorted(files.items())
    }
    manifest_sha256 = hashlib.sha256(canonical_json(file_hashes).encode("utf-8")).hexdigest()
    return file_hashes, manifest_sha256


class AuditChain:
    """Thread-safe append-only SHA-256 hash chain partitioned by tenant_id."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._events: dict[str, list[AuditEvent]] = defaultdict(list)

    def append(self, tenant_id: str, action: str, payload: dict[str, object]) -> AuditEvent:
        with self._lock:
            chain = self._events[tenant_id]
            sequence = len(chain) + 1
            prev_hash = chain[-1].event_hash if chain else GENESIS_HASH
            event_hash = compute_event_hash(
                sequence=sequence,
                tenant_id=tenant_id,
                action=action,
                payload=payload,
                prev_hash=prev_hash,
            )
            event = AuditEvent(
                sequence=sequence,
                tenant_id=tenant_id,
                action=action,
                payload=payload,
                prev_hash=prev_hash,
                event_hash=event_hash,
            )
            chain.append(event)
            return event

    def get_events(self, tenant_id: str) -> list[AuditEvent]:
        with self._lock:
            return list(self._events[tenant_id])

    def verify(self, tenant_id: str) -> tuple[bool, int, str | None]:
        with self._lock:
            chain = self._events[tenant_id]
            expected_prev = GENESIS_HASH
            for idx, ev in enumerate(chain, start=1):
                if ev.sequence != idx:
                    return False, len(chain), f"Sequence mismatch at index {idx}: got {ev.sequence}"
                if ev.prev_hash != expected_prev:
                    return False, len(chain), f"Broken prev_hash link at sequence {idx}"
                recomputed = compute_event_hash(
                    sequence=ev.sequence,
                    tenant_id=ev.tenant_id,
                    action=ev.action,
                    payload=ev.payload,
                    prev_hash=ev.prev_hash,
                )
                if ev.event_hash != recomputed:
                    return False, len(chain), f"Tampered event_hash at sequence {idx}"
                expected_prev = ev.event_hash
            return True, len(chain), None
