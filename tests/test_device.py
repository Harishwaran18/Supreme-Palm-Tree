from __future__ import annotations

from palmlink.services.device import (
    device_info,
    parse_awake,
    parse_battery,
    parse_ip,
    parse_storage,
    parse_uptime,
)

BATTERY = """Current Battery Service state:
  AC powered: false
  USB powered: true
  status: 2
  level: 76
  voltage: 4210
  temperature: 305
"""


def test_parse_battery() -> None:
    battery = parse_battery(BATTERY)
    assert battery.level == 76
    assert battery.status == "charging"
    assert battery.temperature_c == 30.5
    assert battery.charging is True


def test_parse_battery_handles_garbage() -> None:
    battery = parse_battery("level: not-a-number\n")
    assert battery.level == 0
    assert battery.status == "unknown"


def test_parse_storage() -> None:
    output = (
        "Filesystem      1K-blocks      Used Available Use% Mounted on\n"
        "/dev/block/dm-5 115663616  56000000  59663616  49% /data\n"
    )
    storage = parse_storage(output)
    assert storage.total_bytes == 115663616 * 1024
    assert storage.used_bytes == 56000000 * 1024
    assert storage.available_bytes == 59663616 * 1024


def test_parse_awake() -> None:
    assert parse_awake("  mWakefulness=Awake\n") is True
    assert parse_awake("  mWakefulness=Asleep\n") is False
    assert parse_awake("Display Power: state=ON\n") is True


def test_parse_ip() -> None:
    output = (
        "3: wlan0: <BROADCAST> mtu 1500\n    inet 192.168.1.77/24 brd 192.168.1.255 scope global\n"
    )
    assert parse_ip(output) == "192.168.1.77"
    assert parse_ip("no address here") is None


def test_parse_uptime() -> None:
    assert parse_uptime("12345.67 98765.43\n") == 12345
    assert parse_uptime("") == 0


def test_device_info(adb) -> None:
    info = device_info(adb, "R58M12345")
    assert info.model == "SM-G973F"
    assert info.android_version == "13"
    assert info.sdk == 33
    assert info.screen_width == 1080
    assert info.ip_address == "192.168.1.77"
    assert info.battery.level == 76
    assert info.storage.total_bytes > 0
    payload = info.as_dict()
    assert payload["battery"]["level"] == 76
