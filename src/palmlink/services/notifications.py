"""Notification mirroring.

Android does not expose a notification API to the ``shell`` user, so PalmLink
parses ``dumpsys notification --noredact``. That output is stable enough to be
useful but differs between OEMs, therefore every field is best effort and the
parser never raises on malformed input.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from ..adb import AdbClient

_RECORD = re.compile(r"^\s*NotificationRecord\(", re.MULTILINE)
_PKG = re.compile(r"\bpkg=([A-Za-z0-9_.]+)")
_ID = re.compile(r"\bid=(-?\d+)")
_TAG = re.compile(r"\btag=(\S+)")
_WHEN = re.compile(r"\bwhen=(\d{10,})")
_CHANNEL = re.compile(r"\bchannel=([\w.-]+)")
_CATEGORY = re.compile(r"\bcategory=([\w.]+)")
_UID = re.compile(r"\buser=(\d+)")
_TITLE = re.compile(r"android\.title=(?:String \()?(.*?)\)?$", re.MULTILINE)
_TEXT = re.compile(r"android\.text=(?:String \()?(.*?)\)?$", re.MULTILINE)
_BIG_TEXT = re.compile(r"android\.bigText=(?:String \()?(.*?)\)?$", re.MULTILINE)
_KEY = re.compile(r"\bkey=([^\s]+)")

CALL_PACKAGES = {
    "com.android.dialer",
    "com.google.android.dialer",
    "com.samsung.android.dialer",
    "com.android.incallui",
    "com.oneplus.dialer",
    "com.android.server.telecom",
}


@dataclass(slots=True)
class Notification:
    key: str
    package: str
    notification_id: int
    tag: str | None = None
    title: str = ""
    text: str = ""
    when: int = 0
    channel: str | None = None
    category: str | None = None
    ongoing: bool = False
    is_call: bool = False
    is_group_summary: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _clean(value: str | None) -> str:
    if not value:
        return ""
    value = value.strip()
    if value in {"null", "String (null)"}:
        return ""
    return value


def parse_notifications(output: str) -> list[Notification]:
    """Parse the ``Notification List`` section of ``dumpsys notification``."""
    if "NotificationRecord(" not in output:
        return []

    blocks = _RECORD.split(output)[1:]
    results: dict[str, Notification] = {}
    for block in blocks:
        pkg_match = _PKG.search(block)
        if not pkg_match:
            continue
        package = pkg_match.group(1)
        id_match = _ID.search(block)
        notification_id = int(id_match.group(1)) if id_match else -1
        tag_match = _TAG.search(block)
        tag = tag_match.group(1) if tag_match and tag_match.group(1) != "null" else None

        title = _clean(_first(_TITLE, block))
        text = _clean(_first(_TEXT, block))
        if not text:
            text = _clean(_first(_BIG_TEXT, block))

        key_match = _KEY.search(block)
        key = key_match.group(1) if key_match else f"{package}:{notification_id}:{tag or ''}"

        when_match = _WHEN.search(block)
        category_match = _CATEGORY.search(block)
        category = category_match.group(1) if category_match else None

        notification = Notification(
            key=key,
            package=package,
            notification_id=notification_id,
            tag=tag,
            title=title,
            text=text,
            when=int(when_match.group(1)) if when_match else 0,
            channel=(_CHANNEL.search(block).group(1) if _CHANNEL.search(block) else None),
            category=category,
            ongoing="ongoing=true" in block,
            is_call=category == "call" or package in CALL_PACKAGES,
            is_group_summary="groupSummary=true" in block,
        )
        # Later records for the same key win; they are the most recent state.
        results[key] = notification

    notifications = list(results.values())
    notifications.sort(key=lambda item: item.when, reverse=True)
    return notifications


def _first(pattern: re.Pattern[str], block: str) -> str | None:
    match = pattern.search(block)
    return match.group(1) if match else None


def list_notifications(adb: AdbClient, serial: str) -> list[Notification]:
    output = adb.shell(serial, "dumpsys", "notification", "--noredact", timeout=30)
    return parse_notifications(output)


def open_app(adb: AdbClient, serial: str, package: str) -> None:
    """Bring an app to the foreground, used as the action for a notification."""
    adb.shell(
        serial,
        "monkey",
        "-p",
        package,
        "-c",
        "android.intent.category.LAUNCHER",
        "1",
    )


def collapse_shade(adb: AdbClient, serial: str) -> None:
    adb.shell_str(serial, "cmd statusbar collapse")
