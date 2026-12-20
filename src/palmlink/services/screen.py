"""Screen capture, touch injection and native scrcpy sessions."""

from __future__ import annotations

import io
import logging
import os
import shutil
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from ..adb import AdbClient, quote_text
from ..errors import PalmLinkError, UnsupportedFeatureError

logger = logging.getLogger(__name__)

KEYS = {
    "home": "KEYCODE_HOME",
    "back": "KEYCODE_BACK",
    "recents": "KEYCODE_APP_SWITCH",
    "power": "KEYCODE_POWER",
    "wake": "KEYCODE_WAKEUP",
    "sleep": "KEYCODE_SLEEP",
    "volume_up": "KEYCODE_VOLUME_UP",
    "volume_down": "KEYCODE_VOLUME_DOWN",
    "mute": "KEYCODE_VOLUME_MUTE",
    "enter": "KEYCODE_ENTER",
    "delete": "KEYCODE_DEL",
    "tab": "KEYCODE_TAB",
    "escape": "KEYCODE_ESCAPE",
    "menu": "KEYCODE_MENU",
    "notifications": "KEYCODE_NOTIFICATION",
    "camera": "KEYCODE_CAMERA",
    "play_pause": "KEYCODE_MEDIA_PLAY_PAUSE",
    "next": "KEYCODE_MEDIA_NEXT",
    "previous": "KEYCODE_MEDIA_PREVIOUS",
}

RAW_HEADER = struct.Struct("<IIII")


def _jpeg_available() -> bool:
    try:
        import PIL  # noqa: F401
    except ImportError:
        return False
    return True


def png_to_jpeg(png: bytes, quality: int = 60) -> bytes:
    from PIL import Image

    with Image.open(io.BytesIO(png)) as image:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="JPEG", quality=quality, optimize=False)
        return buffer.getvalue()


def raw_to_jpeg(raw: bytes, quality: int = 60) -> bytes:
    """Convert a raw ``screencap`` dump into JPEG.

    Raw capture avoids on-device PNG compression, which is the main bottleneck
    for frame rate on most phones.
    """
    from PIL import Image

    if len(raw) < RAW_HEADER.size:
        raise PalmLinkError("short screencap frame")
    width, height, pixel_format, _colorspace = RAW_HEADER.unpack_from(raw, 0)
    if pixel_format not in (1, 2):  # 1 = RGBA_8888, 2 = RGBX_8888
        raise PalmLinkError(f"unsupported screencap pixel format {pixel_format}")
    expected = width * height * 4
    pixels = raw[RAW_HEADER.size : RAW_HEADER.size + expected]
    if len(pixels) < expected:
        raise PalmLinkError("truncated screencap frame")
    with Image.frombytes("RGBA", (width, height), pixels) as image:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="JPEG", quality=quality, optimize=False)
        return buffer.getvalue()


def screenshot_png(adb: AdbClient, serial: str) -> bytes:
    return adb.exec_out(serial, "screencap", "-p", timeout=30)


def frame_jpeg(adb: AdbClient, serial: str, quality: int = 60) -> bytes:
    """Return one JPEG frame, preferring the fast raw path when Pillow exists."""
    if _jpeg_available():
        try:
            raw = adb.exec_out(serial, "screencap", timeout=30)
            return raw_to_jpeg(raw, quality)
        except (PalmLinkError, ValueError):
            logger.debug("raw frame failed, falling back to PNG", exc_info=True)
    return (
        png_to_jpeg(screenshot_png(adb, serial), quality)
        if _jpeg_available()
        else screenshot_png(adb, serial)
    )


# -- input injection ------------------------------------------------------


def tap(adb: AdbClient, serial: str, x: int, y: int) -> None:
    adb.shell(serial, "input", "tap", str(x), str(y))


def swipe(
    adb: AdbClient,
    serial: str,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    duration_ms: int = 300,
) -> None:
    adb.shell(
        serial,
        "input",
        "swipe",
        str(x1),
        str(y1),
        str(x2),
        str(y2),
        str(duration_ms),
    )


def long_press(adb: AdbClient, serial: str, x: int, y: int, duration_ms: int = 700) -> None:
    swipe(adb, serial, x, y, x, y, duration_ms)


def type_text(adb: AdbClient, serial: str, text: str) -> None:
    adb.shell_str(serial, f"input text {quote_text(text)}")


def press_key(adb: AdbClient, serial: str, key: str) -> None:
    code = KEYS.get(key)
    if code is None:
        if key.startswith("KEYCODE_") and key.isupper():
            code = key
        else:
            raise PalmLinkError(f"unknown key '{key}'")
    adb.shell(serial, "input", "keyevent", code)


def scroll(adb: AdbClient, serial: str, direction: str) -> None:
    axis = "vertical" if direction in {"up", "down"} else "horizontal"
    steps = -3 if direction in {"down", "right"} else 3
    adb.shell(serial, "input", "roll", str(steps), str(steps), axis)


def set_awake(adb: AdbClient, serial: str, awake: bool) -> None:
    press_key(adb, serial, "wake" if awake else "sleep")


def expand_shade(adb: AdbClient, serial: str, action: str) -> None:
    command = {
        "expand": "cmd statusbar expand-notifications",
        "collapse": "cmd statusbar collapse",
        "settings": "cmd statusbar expand-settings",
    }[action]
    adb.shell_str(serial, command)


# -- native scrcpy sessions ----------------------------------------------


@dataclass
class ScrcpySession:
    serial: str
    process: subprocess.Popen[bytes]
    record_path: Path | None = None
    command: list[str] = field(default_factory=list)

    @property
    def running(self) -> bool:
        return self.process.poll() is None


class ScrcpyManager:
    """Start and stop ``scrcpy`` windows for a device.

    scrcpy gives hardware accelerated mirroring plus audio forwarding, which
    the browser based mirror cannot provide. Both modes share the same input
    pipeline on the device.
    """

    def __init__(self, binary: str = "scrcpy", adb_binary: str = "adb") -> None:
        self.binary = binary
        self.adb_binary = adb_binary
        self._sessions: dict[str, ScrcpySession] = {}

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def status(self, serial: str) -> dict[str, object]:
        session = self._sessions.get(serial)
        if session and session.running:
            return {
                "running": True,
                "record_path": str(session.record_path) if session.record_path else None,
            }
        if session:
            self._sessions.pop(serial, None)
        return {"running": False, "record_path": None}

    def start(
        self,
        serial: str,
        *,
        max_size: int = 1024,
        bitrate: str = "8M",
        audio: bool = False,
        record_dir: Path | None = None,
    ) -> dict[str, object]:
        if not self.available():
            raise UnsupportedFeatureError(
                "Native mirror",
                "scrcpy is not installed on this computer. Install it from "
                "https://github.com/Genymobile/scrcpy or use the web mirror.",
            )
        existing = self._sessions.get(serial)
        if existing and existing.running:
            return self.status(serial)

        command = [
            self.binary,
            "--serial",
            serial,
            "--max-size",
            str(max_size),
            "--video-bit-rate",
            bitrate,
            "--window-title",
            f"PalmLink — {serial}",
            "--stay-awake",
        ]
        command.append("--audio" if audio else "--no-audio")

        record_path: Path | None = None
        if record_dir is not None:
            record_dir.mkdir(parents=True, exist_ok=True)
            record_path = record_dir / f"palmlink-{serial.replace(':', '-')}.mp4"
            command += ["--record", str(record_path)]

        env = dict(os.environ)
        env["ADB"] = shutil.which(self.adb_binary) or self.adb_binary
        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=env,
        )
        self._sessions[serial] = ScrcpySession(
            serial=serial,
            process=process,
            record_path=record_path,
            command=command,
        )
        logger.info("started scrcpy session for %s", serial)
        return {"running": True, "record_path": str(record_path) if record_path else None}

    def stop(self, serial: str) -> dict[str, object]:
        session = self._sessions.pop(serial, None)
        if session and session.running:
            session.process.terminate()
            try:
                session.process.wait(timeout=5)
            except subprocess.TimeoutExpired:  # pragma: no cover - defensive
                session.process.kill()
        return {"running": False, "record_path": None}

    def stop_all(self) -> None:
        for serial in list(self._sessions):
            self.stop(serial)
