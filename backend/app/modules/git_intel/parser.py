"""Lossless parsers for NUL-delimited Git plumbing output.

GitPython's high-level diff API decodes paths and does not expose combined
numstat + rename status reliably for merge commits. Using `git diff-tree -z`
with raw bytes preserves unusual filenames and binary file markers.
"""

from __future__ import annotations

from app.modules.git_intel.models import FileChange, FileChangeKind, TreeEntry
from app.modules.git_intel.security import decode_git_bytes, safe_tree_path

_STATUS_TO_KIND: dict[bytes, FileChangeKind] = {
    b"A": FileChangeKind.ADDED,
    b"D": FileChangeKind.DELETED,
    b"M": FileChangeKind.MODIFIED,
    b"R": FileChangeKind.RENAMED,
    b"C": FileChangeKind.COPIED,
    b"T": FileChangeKind.TYPE_CHANGED,
}


class GitParseError(ValueError):
    """Raised when Git plumbing output does not match the expected format."""


def _tokens(raw: bytes) -> list[bytes]:
    parts = raw.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    return parts


def _parse_raw_section(parts: list[bytes], index: int) -> tuple[list[FileChange], int]:
    changes: list[FileChange] = []
    while index < len(parts) and parts[index].startswith(b":"):
        header = parts[index]
        index += 1
        status = header.rsplit(b" ", 1)[-1]
        kind = _STATUS_TO_KIND.get(status[:1])
        if kind is None:
            raise GitParseError(f"Unsupported Git change status: {status!r}")
        old_path: str | None = None
        if kind in (FileChangeKind.RENAMED, FileChangeKind.COPIED):
            if index + 1 >= len(parts):
                raise GitParseError("Missing rename/copy paths in diff-tree output")
            old_path = decode_git_bytes(parts[index])
            path = decode_git_bytes(parts[index + 1])
            index += 2
        else:
            if index >= len(parts):
                raise GitParseError("Missing path in diff-tree output")
            path = decode_git_bytes(parts[index])
            if kind == FileChangeKind.DELETED:
                old_path = path
            index += 1
        safe_tree_path(path)
        if old_path is not None:
            safe_tree_path(old_path)
        changes.append(FileChange(path=path, old_path=old_path, kind=kind))
    return changes, index


def _parse_numstat_section(parts: list[bytes], index: int) -> dict[str, tuple[int, int, bool]]:
    counts: dict[str, tuple[int, int, bool]] = {}
    while index < len(parts):
        header_parts = parts[index].split(b"\t")
        index += 1
        if len(header_parts) < 3:
            raise GitParseError("Malformed numstat header")
        ins_raw, del_raw, first_path = header_parts[0], header_parts[1], header_parts[2]
        is_binary = ins_raw == b"-" and del_raw == b"-"
        if not is_binary:
            try:
                insertions, deletions = int(ins_raw), int(del_raw)
            except ValueError as exc:
                raise GitParseError("Malformed numstat counts") from exc
        else:
            insertions, deletions = 0, 0

        if first_path == b"":
            # Renames/copies in numstat -z emit an empty third field followed by
            # NUL-separated old and new paths.
            if index + 1 >= len(parts):
                raise GitParseError("Missing rename paths in numstat output")
            path = decode_git_bytes(parts[index + 1])
            index += 2
        else:
            path = decode_git_bytes(first_path)
        counts[path] = (insertions, deletions, is_binary)
    return counts


def parse_diff_tree_z(raw: bytes) -> list[FileChange]:
    """Parse combined `git diff-tree --raw --numstat -M -z` output."""
    parts = _tokens(raw)
    changes, index = _parse_raw_section(parts, 0)
    counts = _parse_numstat_section(parts, index)
    for change in changes:
        insertions, deletions, is_binary = counts.get(change.path, (0, 0, False))
        change.insertions = insertions
        change.deletions = deletions
        change.is_binary = is_binary
    return changes


def parse_ls_tree_z(raw: bytes) -> list[TreeEntry]:
    """Parse `git ls-tree -r -l -z --full-tree <sha>` output."""
    entries: list[TreeEntry] = []
    for record in _tokens(raw):
        metadata, sep, raw_path = record.partition(b"\t")
        if not sep:
            raise GitParseError("Malformed ls-tree record")
        fields = metadata.split()
        if len(fields) != 4:
            raise GitParseError("Malformed ls-tree metadata")
        mode, obj_type, blob_sha, size_raw = fields
        path = decode_git_bytes(raw_path)
        safe_tree_path(path)
        if obj_type != b"blob":
            continue
        entries.append(
            TreeEntry(
                path=path,
                blob_sha=blob_sha.decode("ascii"),
                size_bytes=int(size_raw),
                mode=mode.decode("ascii"),
            )
        )
    return entries
