"""Runtime capability detection.

Android shells differ a lot between versions and vendors. Instead of letting
features fail with confusing errors, PalmLink probes each capability once per
device and lets the UI hide or explain what is unavailable.
"""

from __future__ import annotations

import shutil
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from ..adb import AdbClient


@dataclass(slots=True)
class Capabilities:
    notifications: bool = False
    sms_read: bool = False
    sms_compose: bool = True
    call_control: bool = False
    clipboard_read: bool = False
    clipboard_write: bool = False
    files: bool = True
    apps: bool = True
    scrcpy: bool = False
    call_audio: bool = False
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class CapabilityCache:
    """Probe capabilities lazily and cache them for ``ttl`` seconds."""

    def __init__(self, ttl: float = 300.0) -> None:
        self.ttl = ttl
        self._cache: dict[str, tuple[float, Capabilities]] = {}

    def invalidate(self, serial: str | None = None) -> None:
        if serial is None:
            self._cache.clear()
        else:
            self._cache.pop(serial, None)

    def get(self, adb: AdbClient, serial: str, scrcpy_binary: str = "scrcpy") -> Capabilities:
        cached = self._cache.get(serial)
        if cached and time.monotonic() - cached[0] < self.ttl:
            return cached[1]
        caps = probe(adb, serial, scrcpy_binary)
        self._cache[serial] = (time.monotonic(), caps)
        return caps


def _has_shell_command(adb: AdbClient, serial: str, name: str) -> bool:
    try:
        listing = adb.shell(serial, "cmd", "-l", timeout=20)
    except Exception:  # older devices have no ``cmd``
        return False
    return any(line.strip() == name for line in listing.splitlines())


def probe(adb: AdbClient, serial: str, scrcpy_binary: str = "scrcpy") -> Capabilities:
    caps = Capabilities(scrcpy=shutil.which(scrcpy_binary) is not None)

    try:
        dump = adb.shell(serial, "dumpsys", "notification", "--noredact", timeout=30)
        caps.notifications = "NotificationRecord(" in dump
        if not caps.notifications:
            caps.notes.append("Notification dump is empty; notification mirroring is unavailable.")
    except Exception:
        caps.notes.append("Could not read notifications on this device.")

    try:
        sms = adb.shell_str(
            serial,
            'content query --uri content://sms --projection _id --sort "date DESC"',
            timeout=30,
        )
        caps.sms_read = "Row:" in sms or "No result found" in sms
        if not caps.sms_read:
            caps.notes.append("SMS history needs the companion app on this Android version.")
    except Exception:
        caps.notes.append("SMS history is blocked by the device.")

    caps.call_control = _has_shell_command(adb, serial, "telecom")
    if not caps.call_control:
        caps.notes.append("Call control falls back to key events; answer/end may be unreliable.")

    has_clipboard = _has_shell_command(adb, serial, "clipboard")
    caps.clipboard_read = has_clipboard
    caps.clipboard_write = has_clipboard
    if not has_clipboard:
        caps.notes.append("Clipboard sync is unavailable on this ROM.")

    caps.notes.append(
        "Call audio needs a Bluetooth HFP pairing between the phone and this computer."
    )
    return caps
