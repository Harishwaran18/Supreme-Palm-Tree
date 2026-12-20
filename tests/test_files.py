from __future__ import annotations

import posixpath

import pytest

from palmlink.errors import PathNotAllowedError, ValidationError
from palmlink.services.files import (
    delete,
    list_dir,
    make_dir,
    parse_listing,
    safe_remote_path,
)

LISTING = """total 12
drwxrwx--x 4 root sdcard_rw 4096 2024-05-01 10:00 DCIM
drwxrwx--x 2 root sdcard_rw 4096 2024-05-01 10:00 Download
-rw-rw---- 1 u0_a123 ext_data_rw 1536 2024-05-02 11:30 notes.txt
lrwxrwxrwx 1 root root 21 2024-05-01 10:00 sdcard -> /storage/self/primary
"""


def test_parse_listing() -> None:
    entries = parse_listing(LISTING, "/sdcard")
    names = [entry.name for entry in entries]
    assert names == ["DCIM", "Download", "notes.txt", "sdcard"]
    notes = entries[2]
    assert notes.is_dir is False
    assert notes.size == 1536
    assert notes.path == "/sdcard/notes.txt"
    assert entries[3].is_link is True


def test_safe_path_allows_root_and_children() -> None:
    assert safe_remote_path(None, "/sdcard") == "/sdcard"
    assert safe_remote_path("/sdcard/DCIM", "/sdcard") == "/sdcard/DCIM"
    assert safe_remote_path("DCIM/Camera", "/sdcard") == "/sdcard/DCIM/Camera"


def test_safe_path_rejects_traversal() -> None:
    with pytest.raises(PathNotAllowedError):
        safe_remote_path("/sdcard/../etc/passwd", "/sdcard")
    with pytest.raises(PathNotAllowedError):
        safe_remote_path("../../etc/passwd", "/sdcard")
    with pytest.raises(PathNotAllowedError):
        safe_remote_path("/data/local/tmp", "/sdcard")


def test_safe_path_rejects_null_byte() -> None:
    with pytest.raises(ValidationError):
        safe_remote_path("/sdcard/bad\x00name", "/sdcard")


def test_list_dir(adb) -> None:
    entries = list_dir(adb, "R58M12345", "/sdcard", "/sdcard")
    assert [entry.name for entry in entries][:2] == ["DCIM", "Download"]


def test_delete_refuses_root(adb) -> None:
    with pytest.raises(PathNotAllowedError):
        delete(adb, "R58M12345", "/sdcard", "/sdcard")


def test_make_dir(adb) -> None:
    assert make_dir(adb, "R58M12345", "/sdcard/New", "/sdcard") == "/sdcard/New"


def test_parent_of_nested_path() -> None:
    assert posixpath.dirname("/sdcard/DCIM/Camera") == "/sdcard/DCIM"
