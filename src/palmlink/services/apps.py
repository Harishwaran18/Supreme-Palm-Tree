"""Installed applications: listing, launching and housekeeping."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..adb import AdbClient

_ACTIVITY = re.compile(
    r"(?:mResumedActivity|topResumedActivity)[^}]*?([A-Za-z0-9_.]+)/([A-Za-z0-9_.$]+)"
)


@dataclass(slots=True)
class App:
    package: str
    apk_path: str | None = None
    system: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_packages(output: str, *, system: bool = False) -> list[App]:
    apps: list[App] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line.startswith("package:"):
            continue
        payload = line[len("package:") :]
        if "=" in payload:
            apk_path, _, package = payload.partition("=")
        else:
            apk_path, package = None, payload
        if package:
            apps.append(App(package=package, apk_path=apk_path or None, system=system))
    apps.sort(key=lambda app: app.package)
    return apps


def list_apps(adb: AdbClient, serial: str, *, include_system: bool = False) -> list[App]:
    installed = parse_packages(adb.shell(serial, "pm", "list", "packages", "-3", "-f"))
    if include_system:
        installed += parse_packages(
            adb.shell(serial, "pm", "list", "packages", "-s", "-f"), system=True
        )
    return installed


def launch(adb: AdbClient, serial: str, package: str) -> dict[str, Any]:
    output = adb.shell(
        serial,
        "monkey",
        "-p",
        package,
        "-c",
        "android.intent.category.LAUNCHER",
        "1",
        timeout=30,
    )
    return {"ok": "No activities found" not in output, "detail": output.strip()[-300:]}


def force_stop(adb: AdbClient, serial: str, package: str) -> None:
    adb.shell(serial, "am", "force-stop", package)


def uninstall(adb: AdbClient, serial: str, package: str) -> dict[str, Any]:
    output = adb.shell(serial, "pm", "uninstall", package, timeout=120)
    return {"ok": "Success" in output, "detail": output.strip()[:300]}


def install(adb: AdbClient, serial: str, apk: Path) -> dict[str, Any]:
    output = adb.install(serial, apk)
    return {"ok": "Success" in output, "detail": output.strip()[-500:]}


def current_app(adb: AdbClient, serial: str) -> dict[str, str | None]:
    output = adb.shell_str(
        serial, "dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity'"
    )
    match = _ACTIVITY.search(output)
    if not match:
        return {"package": None, "activity": None}
    return {"package": match.group(1), "activity": match.group(2)}
