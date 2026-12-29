"""Filesystem artifact storage confinement and integrity tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import Settings
from app.services.artifact_store import ArtifactRecord, ArtifactStore


def test_store_and_read_json_and_bytes(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None, artifact_root=tmp_path / "artifacts", clone_root=tmp_path / "repos"
    )
    store = ArtifactStore(settings)
    payload = {"nodes": [1, 2], "label": "café"}
    record = store.store_json("run-1", "file_graph", payload)
    assert record.kind == "file_graph"
    assert record.relative_path == "run-1/file_graph.json"
    assert record.media_type == "application/json"
    assert record.size_bytes > 0
    assert store.read_json(record) == payload

    binary = store.store_bytes(
        "run-1", "report_pdf", b"%PDF-1.4 fake", media_type="application/pdf"
    )
    assert binary.relative_path == "run-1/report_pdf.bin"
    assert binary.media_type == "application/pdf"
    assert store.read_bytes(binary) == b"%PDF-1.4 fake"


def test_checksum_mismatch_is_rejected(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None, artifact_root=tmp_path / "artifacts", clone_root=tmp_path / "repos"
    )
    store = ArtifactStore(settings)
    record = store.store_json("run-1", "report_json", {"ok": True})
    (store.root / record.relative_path).write_text('{"ok": false}', encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        store.read_bytes(record)


def test_path_traversal_and_invalid_identifiers_are_rejected(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None, artifact_root=tmp_path / "artifacts", clone_root=tmp_path / "repos"
    )
    store = ArtifactStore(settings)
    with pytest.raises(ValueError, match="Invalid artifact identifier"):
        store.store_json("../escape", "file_graph", {})
    with pytest.raises(ValueError, match="Invalid artifact identifier"):
        store.store_json("run-1", "../file_graph", {})
    forged = ArtifactRecord(
        kind="file_graph",
        relative_path="../secret.txt",
        checksum_sha256="0" * 64,
        size_bytes=0,
        media_type="text/plain",
    )
    with pytest.raises(ValueError, match="escapes"):
        store.read_bytes(forged)
