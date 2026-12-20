"""Call state and call control.

Call audio cannot travel over ADB. To hear calls on the laptop, pair the phone
with the laptop as a Bluetooth headset (HFP); Android then routes call audio to
the laptop while PalmLink keeps showing caller details and lets you answer or
hang up. See ``docs/SETUP-ANDROID.md``.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from ..adb import AdbClient

CALL_STATES = {0: "idle", 1: "ringing", 2: "offhook"}
_CALL_STATE = re.compile(r"mCallState=(\d)")
_NUMBER = re.compile(r"mCallIncomingNumber=([+\d*#]+)")

ANSWER_COMMANDS = (
    ("telecom", "cmd telecom accept-ringing-call"),
    ("headset_hook", "input keyevent 79"),
    ("call_button", "input keyevent 5"),
)

END_COMMANDS = (
    ("telecom", "cmd telecom end-call"),
    ("end_key", "input keyevent 6"),
    ("headset_hook", "input keyevent 79"),
)

_FAILURE_MARKERS = (
    "unknown command",
    "exception",
    "error:",
    "not found",
    "permission denial",
    "java.lang",
)


@dataclass(slots=True)
class CallState:
    state: str = "idle"
    number: str | None = None
    incoming: bool = False
    updated_at: float = 0.0

    @property
    def active(self) -> bool:
        return self.state != "idle"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_call_state(output: str, *, updated_at: float = 0.0) -> CallState:
    states = [int(value) for value in _CALL_STATE.findall(output)]
    numbers = [value for value in _NUMBER.findall(output) if value]
    if not states:
        return CallState(updated_at=updated_at)
    # A ringing SIM outranks an ongoing call on the other SIM.
    code = 1 if 1 in states else max(states)
    return CallState(
        state=CALL_STATES.get(code, "idle"),
        number=numbers[0] if numbers else None,
        incoming=code == 1,
        updated_at=updated_at,
    )


def read_call_state(adb: AdbClient, serial: str) -> CallState:
    output = adb.shell(serial, "dumpsys", "telephony.registry", timeout=30)
    return parse_call_state(output)


def _run_first_success(
    adb: AdbClient, serial: str, commands: tuple[tuple[str, str], ...]
) -> dict[str, Any]:
    attempts: list[dict[str, str]] = []
    for name, command in commands:
        try:
            output = adb.shell_str(serial, command, timeout=15)
        except Exception as exc:  # report every failed strategy
            attempts.append({"strategy": name, "result": str(exc)})
            continue
        lowered = output.lower()
        if any(marker in lowered for marker in _FAILURE_MARKERS):
            attempts.append({"strategy": name, "result": output.strip()[:200]})
            continue
        return {"ok": True, "strategy": name, "attempts": attempts}
    return {"ok": False, "strategy": None, "attempts": attempts}


def answer_call(adb: AdbClient, serial: str) -> dict[str, Any]:
    return _run_first_success(adb, serial, ANSWER_COMMANDS)


def end_call(adb: AdbClient, serial: str) -> dict[str, Any]:
    return _run_first_success(adb, serial, END_COMMANDS)


def set_mute(adb: AdbClient, serial: str, muted: bool) -> dict[str, Any]:
    return _run_first_success(
        adb, serial, (("telecom", f"cmd telecom {'mute' if muted else 'unmute'}"),)
    )


def set_speaker(adb: AdbClient, serial: str, enabled: bool) -> dict[str, Any]:
    return _run_first_success(
        adb, serial, (("telecom", f"cmd telecom speaker-{'on' if enabled else 'off'}"),)
    )


def dial(adb: AdbClient, serial: str, number: str) -> dict[str, Any]:
    digits = re.sub(r"[^\d+#*]", "", number)
    return _run_first_success(
        adb,
        serial,
        (
            ("telecom", f"cmd telecom dial {digits}"),
            ("intent", f"am start -a android.intent.action.DIAL -d tel:{digits}"),
        ),
    )
