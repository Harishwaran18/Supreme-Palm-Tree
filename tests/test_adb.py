from __future__ import annotations

import pytest

from palmlink.adb import AdbClient, parse_devices, parse_props, quote_text
from palmlink.errors import AdbError, AdbNotFoundError

SAMPLE = """List of devices attached
R58M12345              device usb:1-1 product:beyond1q model:SM_G973F device:beyond1q transport_id:1
192.168.1.42:5555      device product:panther model:Pixel_7 device:panther transport_id:2
emulator-5554          unauthorized usb:2-1 transport_id:3
"""


def test_parse_devices_marks_states() -> None:
    devices = parse_devices(SAMPLE)
    assert [device.serial for device in devices] == [
        "R58M12345",
        "192.168.1.42:5555",
        "emulator-5554",
    ]
    assert devices[0].ready and devices[0].kind == "usb"
    assert devices[1].kind == "network"
    assert devices[2].state == "unauthorized"
    assert not devices[2].ready


def test_parse_devices_label_is_human_readable() -> None:
    devices = parse_devices(SAMPLE)
    assert devices[0].label == "SM G973F"
    assert devices[0].as_dict()["ready"] is True


def test_parse_devices_ignores_noise() -> None:
    output = "* daemon not running\nList of devices attached\n\n"
    assert parse_devices(output) == []


def test_parse_props() -> None:
    props = parse_props("[ro.product.model]: [Pixel 7]\n[ro.build.version.sdk]: [34]\n")
    assert props["ro.product.model"] == "Pixel 7"
    assert props["ro.build.version.sdk"] == "34"


def test_quote_text_escapes_spaces() -> None:
    assert quote_text("hello world") == "hello%sworld"
    quoted = quote_text("it's here")
    assert "%s" in quoted
    assert "'" in quoted and quoted.startswith("'")


def test_client_reads_devices(adb: AdbClient) -> None:
    devices = adb.devices()
    assert len(devices) == 3
    assert adb.version() == "1.0.41"


def test_client_shell_and_props(adb: AdbClient) -> None:
    assert adb.props("R58M12345")["ro.product.manufacturer"] == "samsung"
    assert adb.screen_size("R58M12345") == (1080, 2400)
    assert adb.screen_density("R58M12345") == 420


def test_client_raises_on_failure(adb: AdbClient, clean_env) -> None:
    clean_env.setenv("FAKE_ADB_FAIL", "1")
    with pytest.raises(AdbError) as error:
        adb.devices()
    assert "offline" in str(error.value)


def test_missing_binary_raises() -> None:
    client = AdbClient(binary="definitely-not-adb")
    assert client.available() is False
    with pytest.raises(AdbNotFoundError):
        client.devices()


def test_exec_out_returns_bytes(adb: AdbClient) -> None:
    frame = adb.exec_out("R58M12345", "screencap")
    assert frame[:4] == (360).to_bytes(4, "little")
    assert frame[4:8] == (780).to_bytes(4, "little")
