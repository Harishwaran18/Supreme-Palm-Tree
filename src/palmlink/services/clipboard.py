"""Clipboard bridge.

Android restricts background clipboard access, so support depends on the ROM.
Every helper reports whether the operation actually worked instead of pretending
it did.
"""

from __future__ import annotations

import shlex
from typing import Any

from ..adb import AdbClient


def get_clipboard(adb: AdbClient, serial: str) -> dict[str, Any]:
    last_error = "clipboard unavailable"
    for command in ("cmd clipboard get", "dumpsys clipboard"):
        try:
            output = adb.shell_str(serial, command, timeout=15)
        except Exception as exc:  # try the next strategy
            last_error = str(exc)
            continue
        if "Unknown command" in output or "Permission Denial" in output:
            last_error = output.strip()[:200]
            continue
        text = _extract_clip(output)
        if text is not None:
            return {"ok": True, "text": text, "method": command.split()[0]}
        last_error = "clipboard contents unavailable"
    return {"ok": False, "text": "", "method": None, "detail": last_error}


def set_clipboard(adb: AdbClient, serial: str, text: str) -> dict[str, Any]:
    command = f"cmd clipboard set {shlex.quote(text)}"
    try:
        output = adb.shell_str(serial, command, timeout=15)
    except Exception as exc:  # surface the reason to the UI
        return {"ok": False, "method": None, "detail": str(exc)}
    if "Unknown command" in output or "Permission Denial" in output or "Exception" in output:
        return {"ok": False, "method": None, "detail": output.strip()[:200]}
    return {"ok": True, "method": "cmd clipboard"}


def _extract_clip(output: str) -> str | None:
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith("text=") or stripped.startswith("mText="):
            return stripped.split("=", 1)[1].strip()
        if stripped.startswith("Clip:"):
            return stripped.split(":", 1)[1].strip()
    if output.strip() and "clipboard" not in output.lower():
        return output.strip()
    return None
