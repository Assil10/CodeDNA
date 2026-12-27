"""Unit tests for NUL-delimited Git plumbing parsers."""

from __future__ import annotations

import pytest

from app.modules.git_intel.models import FileChangeKind
from app.modules.git_intel.parser import GitParseError, parse_diff_tree_z, parse_ls_tree_z


def test_parse_add_modify_delete_rename_binary() -> None:
    raw = (
        b":000000 100644 0000000000000000000000000000000000000000 "
        b"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa A\x00a.py\x00"
        b":100644 100644 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa "
        b"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb M\x00b.py\x00"
        b":100644 000000 bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb "
        b"0000000000000000000000000000000000000000 D\x00gone.py\x00"
        b":100644 100644 cccccccccccccccccccccccccccccccccccccccc "
        b"cccccccccccccccccccccccccccccccccccccccc R085\x00old name.py\x00new name.py\x00"
        b"3\t1\ta.py\x00"
        b"2\t2\tb.py\x00"
        b"-\t-\tgone.py\x00"
        b"1\t0\t\x00old name.py\x00new name.py\x00"
    )
    changes = parse_diff_tree_z(raw)
    assert len(changes) == 4
    by_path = {c.path: c for c in changes}
    assert by_path["a.py"].kind == FileChangeKind.ADDED
    assert (by_path["a.py"].insertions, by_path["a.py"].deletions) == (3, 1)
    assert by_path["b.py"].kind == FileChangeKind.MODIFIED
    assert (by_path["b.py"].insertions, by_path["b.py"].deletions) == (2, 2)
    assert by_path["gone.py"].kind == FileChangeKind.DELETED
    assert by_path["gone.py"].is_binary is True
    assert by_path["gone.py"].insertions == 0
    rename = by_path["new name.py"]
    assert rename.kind == FileChangeKind.RENAMED
    assert rename.old_path == "old name.py"
    assert rename.insertions == 1


def test_parse_ls_tree_includes_blob_size_and_skips_submodules() -> None:
    raw = (
        b"100644 blob 1111111111111111111111111111111111111111    12\tpkg/a.py\x00"
        b"120000 blob 2222222222222222222222222222222222222222     3\tlink\x00"
        b"160000 commit 3333333333333333333333333333333333333333    0\tsub\x00"
    )
    entries = parse_ls_tree_z(raw)
    assert len(entries) == 2
    assert entries[0].path == "pkg/a.py"
    assert entries[0].size_bytes == 12
    assert entries[1].mode == "120000"


def test_malformed_records_raise() -> None:
    with pytest.raises(GitParseError):
        parse_diff_tree_z(b":100644 100644 a b X\x00file.py\x00")
    with pytest.raises(GitParseError):
        parse_ls_tree_z(b"broken record\x00")
