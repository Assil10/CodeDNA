"""Confined filesystem artifact storage with content checksums."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import Settings

_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class ArtifactRecord(BaseModel):
    kind: str
    relative_path: str
    checksum_sha256: str = Field(min_length=64, max_length=64)
    size_bytes: int = Field(ge=0)
    media_type: str


class ArtifactStore:
    """Store large serialized outputs outside PostgreSQL, confined to `artifact_root`."""

    def __init__(self, settings: Settings) -> None:
        self.root = Path(settings.artifact_root).resolve()

    def _confine(self, relative_path: str) -> Path:
        candidate = (self.root / relative_path).resolve()
        if not candidate.is_relative_to(self.root) or candidate == self.root:
            raise ValueError("Artifact path escapes the configured artifact root")
        return candidate

    @staticmethod
    def _safe_segment(value: str) -> str:
        if not _SAFE_SEGMENT.fullmatch(value):
            raise ValueError(f"Invalid artifact identifier: {value!r}")
        return value

    def store_json(self, run_id: str, kind: str, payload: Any) -> ArtifactRecord:
        safe_run = self._safe_segment(run_id)
        safe_kind = self._safe_segment(kind)
        relative = f"{safe_run}/{safe_kind}.json"
        target = self._confine(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        encoded = json.dumps(payload, indent=2, sort_keys=True, default=str).encode("utf-8")
        target.write_bytes(encoded)
        return ArtifactRecord(
            kind=safe_kind,
            relative_path=relative,
            checksum_sha256=hashlib.sha256(encoded).hexdigest(),
            size_bytes=len(encoded),
            media_type="application/json",
        )

    def store_bytes(
        self, run_id: str, kind: str, payload: bytes, *, media_type: str
    ) -> ArtifactRecord:
        safe_run = self._safe_segment(run_id)
        safe_kind = self._safe_segment(kind)
        relative = f"{safe_run}/{safe_kind}.bin"
        target = self._confine(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        return ArtifactRecord(
            kind=safe_kind,
            relative_path=relative,
            checksum_sha256=hashlib.sha256(payload).hexdigest(),
            size_bytes=len(payload),
            media_type=media_type,
        )

    def read_bytes(self, record: ArtifactRecord) -> bytes:
        target = self._confine(record.relative_path)
        data = target.read_bytes()
        if hashlib.sha256(data).hexdigest() != record.checksum_sha256:
            raise ValueError("Artifact checksum mismatch")
        return data

    def read_json(self, record: ArtifactRecord) -> Any:
        return json.loads(self.read_bytes(record).decode("utf-8"))
