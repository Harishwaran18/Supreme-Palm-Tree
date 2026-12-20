"""SMS history and composing messages.

Reading uses the ``content`` shell command, which works on most devices without
extra permissions. Sending opens the phone's messaging app with the text
pre-filled, because headless sending needs a companion app holding
``SEND_SMS`` (tracked in ``docs/ROADMAP.md``).
"""

from __future__ import annotations

import re
import shlex
from dataclasses import asdict, dataclass
from typing import Any

from ..adb import AdbClient

SMS_TYPES = {
    1: "inbox",
    2: "sent",
    3: "draft",
    4: "outbox",
    5: "failed",
    6: "queued",
}

_ROW_SPLIT = re.compile(r", (?=[A-Za-z_][A-Za-z0-9_]*=)")
_PROJECTION = "_id:address:body:date:type:read"


@dataclass(slots=True)
class Message:
    id: int
    address: str
    body: str
    date: int
    type: int
    read: bool

    @property
    def type_label(self) -> str:
        return SMS_TYPES.get(self.type, "unknown")

    @property
    def incoming(self) -> bool:
        return self.type == 1

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["type_label"] = self.type_label
        payload["incoming"] = self.incoming
        return payload


@dataclass(slots=True)
class Thread:
    address: str
    messages: list[Message]

    @property
    def latest(self) -> Message:
        return self.messages[0]

    @property
    def count(self) -> int:
        return len(self.messages)

    @property
    def unread(self) -> int:
        return sum(1 for message in self.messages if not message.read and message.incoming)

    def as_dict(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "count": self.count,
            "unread": self.unread,
            "latest": self.latest.as_dict(),
            "messages": [message.as_dict() for message in self.messages],
        }


def parse_content_rows(output: str) -> list[dict[str, str]]:
    """Parse ``content query`` output into a list of row dictionaries."""
    rows: list[dict[str, str]] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line.startswith("Row:"):
            continue
        payload = line.split(":", 1)[1].strip()
        # ``Row: 0 _id=1, address=...`` — drop the numeric row index.
        _, _, payload = payload.partition(" ")
        row: dict[str, str] = {}
        for pair in _ROW_SPLIT.split(payload):
            key, sep, value = pair.partition("=")
            if sep:
                row[key.strip()] = value.strip()
        if row:
            rows.append(row)
    return rows


def _as_int(value: str | None, default: int = 0) -> int:
    try:
        return int(value) if value is not None else default
    except ValueError:
        return default


def parse_messages(output: str) -> list[Message]:
    messages: list[Message] = []
    for row in parse_content_rows(output):
        body = row.get("body", "")
        if body == "null":
            body = ""
        messages.append(
            Message(
                id=_as_int(row.get("_id"), -1),
                address=row.get("address", "unknown"),
                body=body.replace("\\n", "\n"),
                date=_as_int(row.get("date")),
                type=_as_int(row.get("type")),
                read=row.get("read") in {"1", "true"},
            )
        )
    messages.sort(key=lambda message: message.date, reverse=True)
    return messages


def list_messages(adb: AdbClient, serial: str, limit: int = 50) -> list[Message]:
    command = f'content query --uri content://sms --projection {_PROJECTION} --sort "date DESC"'
    output = adb.shell_str(serial, command, timeout=30)
    return parse_messages(output)[:limit]


def list_threads(adb: AdbClient, serial: str, limit: int = 100) -> list[Thread]:
    grouped: dict[str, list[Message]] = {}
    for message in list_messages(adb, serial, limit=limit):
        grouped.setdefault(message.address, []).append(message)
    threads = [Thread(address=address, messages=messages) for address, messages in grouped.items()]
    threads.sort(key=lambda thread: thread.latest.date, reverse=True)
    return threads


def send_message(adb: AdbClient, serial: str, to: str, body: str) -> dict[str, Any]:
    """Open the SMS composer on the phone with the message pre-filled."""
    uri = f"sms:{to}"
    command = (
        "am start -a android.intent.action.SENDTO "
        f"-d {shlex.quote(uri)} --es sms_body {shlex.quote(body)} --ez exit_on_sent true"
    )
    output = adb.shell_str(serial, command, timeout=30)
    return {
        "ok": "Error" not in output,
        "method": "compose",
        "delivered": False,
        "detail": output.strip()[:300],
        "hint": "The message is pre-filled on the phone. Press send there, or install the "
        "PalmLink companion app for headless sending.",
    }
