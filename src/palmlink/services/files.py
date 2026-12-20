"""Browsing, downloading and uploading files on the phone."""

from __future__ import annotations

import posixpath
import re
import shlex
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..adb import AdbClient
from ..errors import PathNotAllowedError, ValidationError

_ENTRY = re.compile(
    r"^(?P<perm>[bcdlps-][rwxsStT-]{9})[.+@]?\s+\d+\s+(?P<owner>\S+)\s+(?P<group>\S+)\s+"
    r"(?P<size>\d+)\s+(?P<date>\d{4}-\d{2}-\d{2})\s+(?P<time>\d{2}:\d{2}(?::\d{2})?)\s+(?P<name>.+)$"
)


@dataclass(slots=True)
class FileEntry:
    name: str
    path: str
    is_dir: bool
    is_link: bool
    size: int
    modified: str
    permissions: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def safe_remote_path(path: str | None, root: str) -> str:
    """Resolve ``path`` and refuse anything outside the allowed root."""
    root = posixpath.normpath(root)
    if not path or path == "/":
        return root
    if "\x00" in path:
        raise ValidationError("path contains a null byte")
    candidate = path if path.startswith("/") else posixpath.join(root, path)
    normalized = posixpath.normpath(candidate)
    if normalized != root and not normalized.startswith(root.rstrip("/") + "/"):
        raise PathNotAllowedError(f"'{normalized}' is outside the allowed root '{root}'")
    return normalized


def parse_listing(output: str, directory: str) -> list[FileEntry]:
    entries: list[FileEntry] = []
    for raw in output.splitlines():
        match = _ENTRY.match(raw.strip())
        if not match:
            continue
        name = match.group("name").strip()
        is_link = match.group("perm").startswith("l")
        if is_link and " -> " in name:
            name = name.split(" -> ", 1)[0]
        if name in {".", ".."}:
            continue
        entries.append(
            FileEntry(
                name=name,
                path=posixpath.join(directory, name),
                is_dir=match.group("perm").startswith("d"),
                is_link=is_link,
                size=int(match.group("size")),
                modified=f"{match.group('date')} {match.group('time')}",
                permissions=match.group("perm"),
            )
        )
    entries.sort(key=lambda entry: (not entry.is_dir, entry.name.lower()))
    return entries


def list_dir(adb: AdbClient, serial: str, path: str, root: str = "/sdcard") -> list[FileEntry]:
    target = safe_remote_path(path, root)
    output = adb.shell_str(serial, f"ls -la {shlex.quote(target)}", timeout=30)
    return parse_listing(output, target)


def pull(
    adb: AdbClient, serial: str, remote: str, destination: Path, root: str = "/sdcard"
) -> Path:
    source = safe_remote_path(remote, root)
    adb.pull(serial, source, destination)
    return destination


def push(adb: AdbClient, serial: str, local: Path, remote: str, root: str = "/sdcard") -> str:
    target = safe_remote_path(remote, root)
    adb.push(serial, local, target)
    return target


def make_dir(adb: AdbClient, serial: str, path: str, root: str = "/sdcard") -> str:
    target = safe_remote_path(path, root)
    adb.shell_str(serial, f"mkdir -p {shlex.quote(target)}")
    return target


def delete(adb: AdbClient, serial: str, path: str, root: str = "/sdcard") -> str:
    target = safe_remote_path(path, root)
    if target == posixpath.normpath(root):
        raise PathNotAllowedError("refusing to delete the root directory")
    adb.shell_str(serial, f"rm -rf {shlex.quote(target)}")
    return target
