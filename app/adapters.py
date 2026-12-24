"""Pluggable export adapters with deterministic output and SHA-256 manifests."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from typing import Protocol

from app.audit import build_manifest
from app.schemas import MatchProposal


class ExportAdapter(Protocol):
    """Protocol for downstream accounting/ERP export formats."""

    name: str

    def export(
        self,
        batch_id: str,
        proposals: list[MatchProposal],
    ) -> tuple[bytes, dict[str, str], str]:
        """Return (payload_bytes, per_file_hashes, manifest_sha256)."""
        ...


def _render_csv(proposals: list[MatchProposal]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "proposal_id",
            "match_type",
            "currency",
            "source_ids",
            "target_ids",
            "source_total",
            "target_total",
            "delta",
            "reviewer_id",
        ]
    )
    for p in sorted(proposals, key=lambda item: item.proposal_id):
        writer.writerow(
            [
                p.proposal_id,
                p.match_type,
                p.currency,
                ";".join(p.source_ids),
                ";".join(p.target_ids),
                str(p.source_total),
                str(p.target_total),
                str(p.delta),
                p.reviewer_id or "",
            ]
        )
    return buf.getvalue().encode("utf-8")


class CanonicalCSVAdapter:
    """Exports approved proposals as deterministic UTF-8 CSV."""

    name = "csv"

    def export(
        self,
        batch_id: str,
        proposals: list[MatchProposal],
    ) -> tuple[bytes, dict[str, str], str]:
        csv_bytes = _render_csv(proposals)
        files = {f"{batch_id}.csv": csv_bytes}
        file_hashes, manifest_sha256 = build_manifest(files)
        return csv_bytes, file_hashes, manifest_sha256


class ManifestZipAdapter:
    """Exports approved proposals as a ZIP containing CSV, JSON, and MANIFEST.json."""

    name = "zip"

    def export(
        self,
        batch_id: str,
        proposals: list[MatchProposal],
    ) -> tuple[bytes, dict[str, str], str]:
        csv_bytes = _render_csv(proposals)
        json_bytes = json.dumps(
            [p.model_dump(mode="json") for p in sorted(proposals, key=lambda x: x.proposal_id)],
            indent=2,
            sort_keys=True,
        ).encode("utf-8")
        data_files = {
            "reconciled.csv": csv_bytes,
            "reconciled.json": json_bytes,
        }
        file_hashes, manifest_sha256 = build_manifest(data_files)
        manifest_bytes = json.dumps(
            {
                "batch_id": batch_id,
                "file_hashes": file_hashes,
                "manifest_sha256": manifest_sha256,
            },
            indent=2,
            sort_keys=True,
        ).encode("utf-8")

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for filename, content in sorted(data_files.items()):
                zf.writestr(filename, content)
            zf.writestr("MANIFEST.json", manifest_bytes)
        return zip_buf.getvalue(), file_hashes, manifest_sha256
