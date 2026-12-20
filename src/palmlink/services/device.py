"""Device level queries: hardware info, battery, storage, network."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from ..adb import AdbClient

BATTERY_STATUS = {
    1: "unknown",
    2: "charging",
    3: "discharging",
    4: "not charging",
    5: "full",
}


@dataclass(slots=True)
class Battery:
    level: int = 0
    status: str = "unknown"
    temperature_c: float = 0.0
    voltage_mv: int = 0
    charging: bool = False


@dataclass(slots=True)
class Storage:
    total_bytes: int = 0
    used_bytes: int = 0
    available_bytes: int = 0


@dataclass(slots=True)
class DeviceInfo:
    serial: str
    model: str = "Android device"
    manufacturer: str = ""
    android_version: str = ""
    sdk: int = 0
    build: str = ""
    abi: str = ""
    screen_width: int = 0
    screen_height: int = 0
    density: int = 0
    awake: bool = True
    ip_address: str | None = None
    uptime_seconds: int = 0
    battery: Battery = field(default_factory=Battery)
    storage: Storage = field(default_factory=Storage)

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        return payload


def parse_battery(output: str) -> Battery:
    values: dict[str, str] = {}
    for raw in output.splitlines():
        key, sep, value = raw.strip().partition(":")
        if sep:
            values[key.strip()] = value.strip()

    def as_int(key: str, default: int = 0) -> int:
        try:
            return int(values.get(key, default))
        except ValueError:
            return default

    status_code = as_int("status")
    return Battery(
        level=as_int("level"),
        status=BATTERY_STATUS.get(status_code, "unknown"),
        temperature_c=round(as_int("temperature") / 10, 1),
        voltage_mv=as_int("voltage"),
        charging=values.get("AC powered") == "true"
        or values.get("USB powered") == "true"
        or values.get("Wireless powered") == "true",
    )


def parse_storage(output: str) -> Storage:
    """Parse ``df -k /data``; blocks are reported in 1K units."""
    for raw in output.splitlines()[1:]:
        parts = raw.split()
        if len(parts) < 4:
            continue
        try:
            total = int(parts[1]) * 1024
            used = int(parts[2]) * 1024
            available = int(parts[3]) * 1024
        except ValueError:
            continue
        return Storage(total_bytes=total, used_bytes=used, available_bytes=available)
    return Storage()


def parse_awake(output: str) -> bool:
    if "mWakefulness=Awake" in output:
        return True
    if "mWakefulness=Asleep" in output or "mWakefulness=Dozing" in output:
        return False
    return "Display Power: state=ON" in output


def parse_ip(output: str) -> str | None:
    match = re.search(r"inet (\d{1,3}(?:\.\d{1,3}){3})", output)
    return match.group(1) if match else None


def parse_uptime(output: str) -> int:
    try:
        return int(float(output.split()[0]))
    except (IndexError, ValueError):
        return 0


def device_info(adb: AdbClient, serial: str) -> DeviceInfo:
    props = adb.props(serial)
    width, height = adb.screen_size(serial)

    def prop(key: str, default: str = "") -> str:
        return props.get(key, default)

    sdk_raw = prop("ro.build.version.sdk", "0")
    ip = parse_ip(adb.shell_str(serial, "ip -f inet addr show wlan0"))
    if ip is None:
        ip = parse_ip(adb.shell_str(serial, "ip -f inet addr show wlan1"))

    return DeviceInfo(
        serial=serial,
        model=prop("ro.product.model", "Android device"),
        manufacturer=prop("ro.product.manufacturer", ""),
        android_version=prop("ro.build.version.release", ""),
        sdk=int(sdk_raw) if sdk_raw.isdigit() else 0,
        build=prop("ro.build.version.incremental", ""),
        abi=prop("ro.product.cpu.abi", ""),
        screen_width=width,
        screen_height=height,
        density=adb.screen_density(serial),
        awake=parse_awake(adb.shell(serial, "dumpsys", "power")),
        ip_address=ip,
        uptime_seconds=parse_uptime(adb.shell(serial, "cat", "/proc/uptime")),
        battery=parse_battery(adb.shell(serial, "dumpsys", "battery")),
        storage=parse_storage(adb.shell_str(serial, "df -k /data")),
    )
