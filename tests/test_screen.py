from __future__ import annotations

import io

import pytest

from palmlink.errors import PalmLinkError
from palmlink.services.screen import (
    frame_jpeg,
    png_to_jpeg,
    press_key,
    raw_to_jpeg,
    screenshot_png,
    swipe,
    tap,
    type_text,
)

PIL = pytest.importorskip("PIL")


def _png_bytes() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGBA", (8, 8), (20, 30, 40, 255)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_screenshot_png(adb) -> None:
    assert screenshot_png(adb, "R58M12345").startswith(b"\x89PNG")


def test_png_to_jpeg() -> None:
    jpeg = png_to_jpeg(_png_bytes(), 50)
    assert jpeg[:2] == b"\xff\xd8"


def test_raw_to_jpeg() -> None:
    import struct

    header = struct.pack("<IIII", 6, 4, 1, 1)
    raw = header + bytes([10, 20, 30, 255]) * 24
    jpeg = raw_to_jpeg(raw, 50)
    assert jpeg[:2] == b"\xff\xd8"


def test_raw_to_jpeg_rejects_short_frame() -> None:
    with pytest.raises(PalmLinkError):
        raw_to_jpeg(b"\x00\x00")


def test_frame_jpeg(adb) -> None:
    assert frame_jpeg(adb, "R58M12345", 50)[:2] == b"\xff\xd8"


def test_tap_command(adb, tmp_path, monkeypatch) -> None:
    log = tmp_path / "adb.log"
    monkeypatch.setenv("FAKE_ADB_LOG", str(log))
    tap(adb, "R58M12345", 120, 340)
    assert "shell input tap 120 340" in log.read_text()


def test_swipe_command(adb, tmp_path, monkeypatch) -> None:
    log = tmp_path / "adb.log"
    monkeypatch.setenv("FAKE_ADB_LOG", str(log))
    swipe(adb, "R58M12345", 1, 2, 3, 4, 250)
    assert "shell input swipe 1 2 3 4 250" in log.read_text()


def test_type_text_escapes_spaces(adb, tmp_path, monkeypatch) -> None:
    log = tmp_path / "adb.log"
    monkeypatch.setenv("FAKE_ADB_LOG", str(log))
    type_text(adb, "R58M12345", "hello world")
    assert "shell input text hello%sworld" in log.read_text()


def test_press_known_and_unknown_keys(adb, tmp_path, monkeypatch) -> None:
    log = tmp_path / "adb.log"
    monkeypatch.setenv("FAKE_ADB_LOG", str(log))
    press_key(adb, "R58M12345", "home")
    assert "shell input keyevent KEYCODE_HOME" in log.read_text()
    with pytest.raises(PalmLinkError):
        press_key(adb, "R58M12345", "nope")
