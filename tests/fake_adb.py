#!/usr/bin/env python3
"""A deterministic stand-in for the real ``adb`` binary, used by the test suite."""

from __future__ import annotations

import base64
import hashlib
import inspect
import os
import struct
import sys
import tempfile
from pathlib import Path

DEVICES = """List of devices attached
R58M12345              device usb:1-1 product:beyond1q model:SM_G973F device:beyond1q transport_id:1
192.168.1.42:5555      device product:panther model:Pixel_7 device:panther transport_id:2
emulator-5554          unauthorized usb:2-1 transport_id:3
"""

PROPS = """[ro.product.model]: [SM-G973F]
[ro.product.manufacturer]: [samsung]
[ro.build.version.release]: [13]
[ro.build.version.sdk]: [33]
[ro.build.version.incremental]: [G973FXXU9]
[ro.product.cpu.abi]: [arm64-v8a]
[ro.serialno]: [R58M12345]
"""

BATTERY = """Current Battery Service state:
  AC powered: false
  USB powered: true
  Wireless powered: false
  status: 2
  health: 2
  present: true
  level: 76
  scale: 100
  voltage: 4210
  temperature: 305
  technology: Li-ion
"""

TELEPHONY_IDLE = """  mCallState=0
  mCallIncomingNumber=
  mForegroundCallState=0
"""

TELEPHONY_RINGING = """  mCallState=1
  mCallIncomingNumber=+919876543210
  mForegroundCallState=0
"""

NOTIFICATIONS = """Notification List:
  NotificationRecord(0x0a1b2c3d: pkg=com.whatsapp user=0 id=101 tag=null when=1700000000000 channel=messages category=msg key=0|com.whatsapp|101|null|10123: Notification(channel=messages pri=0 flags=0x10))
    extras={
      android.title=String (Harish)
      android.text=String (Dinner at 8?)
    }
    groupSummary=false
    ongoing=false
  NotificationRecord(0x0a1b2c4e: pkg=com.google.android.dialer user=0 id=7 tag=null when=1700000001000 channel=incoming_call category=call key=0|com.google.android.dialer|7|null|10124: Notification(channel=incoming_call pri=2 flags=0x8))
    extras={
      android.title=String (Incoming call)
      android.text=String (+91 98765 43210)
    }
    groupSummary=false
    ongoing=true
"""

LISTING = """total 12
drwxrwx--x 4 root sdcard_rw 4096 2024-05-01 10:00 DCIM
drwxrwx--x 2 root sdcard_rw 4096 2024-05-01 10:00 Download
-rw-rw---- 1 u0_a123 ext_data_rw 1536 2024-05-02 11:30 notes.txt
lrwxrwxrwx 1 root root 21 2024-05-01 10:00 sdcard -> /storage/self/primary
"""

SMS = """Row: 0 _id=3, address=+919876543210, body=See you at 8, date=1700000002000, type=1, read=1
Row: 1 _id=2, address=+919876543210, body=On my way, date=1700000001000, type=2, read=1
Row: 2 _id=1, address=+911234567890, body=Your OTP is 4321, date=1700000000000, type=1, read=0
"""

PACKAGES = """package:/data/app/~~abc/com.whatsapp-1/base.apk=com.whatsapp
package:/data/app/~~def/org.telegram.messenger-1/base.apk=org.telegram.messenger
"""

SHELL_COMMANDS = """Available commands:
  clipboard
  notification
  statusbar
  telecom
"""

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


_FRAME_CACHE: dict[tuple[int, int], bytes] = {}


def _frame_cache_file(width: int, height: int) -> Path:
    digest = hashlib.sha256(inspect.getsource(raw_frame).encode()).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"palmlink-frame-{width}x{height}-{digest}.raw"


def raw_frame(width: int = 360, height: int = 780) -> bytes:
    """Draw a plausible home screen so the mirror pipeline shows something real."""
    key = (width, height)
    if key in _FRAME_CACHE:
        return _FRAME_CACHE[key]

    # Each capture is a fresh process, so keep the rendered frame on disk.
    cache_file = _frame_cache_file(width, height)
    try:
        _FRAME_CACHE[key] = cache_file.read_bytes()
        return _FRAME_CACHE[key]
    except OSError:
        pass

    pixels = bytearray(width * height * 4)

    def blend(cx: float, cy: float, color: tuple[int, int, int], alpha: float) -> None:
        index = (int(cy) * width + int(cx)) * 4
        pixels[index : index + 3] = bytes(
            int(existing * (1 - alpha) + target * alpha)
            for existing, target in zip(pixels[index : index + 3], color, strict=True)
        )

    def disc(cx: float, cy: float, radius: float, color: tuple[int, int, int], alpha: float = 1.0):
        left, right = max(0, int(cx - radius)), min(width, int(cx + radius) + 1)
        top, bottom = max(0, int(cy - radius)), min(height, int(cy + radius) + 1)
        for y in range(top, bottom):
            for x in range(left, right):
                if (x - cx) ** 2 + (y - cy) ** 2 <= radius**2:
                    blend(x, y, color, alpha)

    def rounded(
        x: float,
        y: float,
        w: float,
        h: float,
        radius: float,
        color: tuple[int, int, int],
        alpha: float = 1.0,
    ) -> None:
        left, right = int(x), int(x + w)
        top, bottom = int(y), int(y + h)
        for py in range(max(0, top), min(height, bottom)):
            for px in range(max(0, left), min(width, right)):
                dx = max(left + radius - px, 0, px - (right - radius - 1))
                dy = max(top + radius - py, 0, py - (bottom - radius - 1))
                if dx * dx + dy * dy <= radius * radius:
                    blend(px, py, color, alpha)

    # Wallpaper: vertical gradient, brightened towards the top.
    for y in range(height):
        t = y / height
        row = bytes((int(18 + 24 * t), int(24 + 28 * t), int(40 + 40 * t), 255)) * width
        pixels[y * width * 4 : (y + 1) * width * 4] = row

    # Status bar: clock block on the left, signal and battery on the right.
    rounded(width * 0.05, height * 0.026, 26, 7, 3.5, (226, 232, 240), 0.9)
    rounded(width * 0.80, height * 0.026, 12, 7, 2, (226, 232, 240), 0.55)
    rounded(width * 0.875, height * 0.024, 22, 9, 3, (226, 232, 240), 0.35)
    rounded(width * 0.881, height * 0.026, 14, 5, 2, (134, 239, 172), 0.95)

    # Application grid: four columns, three rows, then a page indicator.
    palette = [
        (59, 130, 246),
        (14, 165, 233),
        (16, 185, 129),
        (245, 158, 11),
        (239, 68, 68),
        (139, 92, 246),
        (236, 72, 153),
        (100, 116, 139),
        (34, 197, 94),
        (56, 189, 248),
        (250, 204, 21),
        (168, 85, 247),
    ]
    icon, gap = width * 0.135, width * 0.085
    for row in range(3):
        for column in range(4):
            cx = gap + icon / 2 + column * (icon + gap)
            cy = height * 0.135 + row * height * 0.115
            color = palette[row * 4 + column]
            rounded(cx - icon / 2, cy - icon / 2, icon, icon, icon * 0.28, color, 0.92)
            disc(cx, cy - icon * 0.06, icon * 0.19, (255, 255, 255), 0.9)
            rounded(
                cx - icon * 0.22,
                cy + icon * 0.16,
                icon * 0.44,
                icon * 0.08,
                3,
                (255, 255, 255),
                0.75,
            )

    # Labels under each icon.
    for row in range(3):
        for column in range(4):
            cx = gap + icon / 2 + column * (icon + gap)
            cy = height * 0.135 + row * height * 0.115 + icon * 0.72
            rounded(cx - icon * 0.28, cy, icon * 0.56, 4, 2, (203, 213, 225), 0.45)

    # Clock widget.
    rounded(width * 0.08, height * 0.455, width * 0.84, height * 0.105, 18, (255, 255, 255), 0.06)
    rounded(width * 0.13, height * 0.482, width * 0.26, 10, 5, (226, 232, 240), 0.9)
    rounded(width * 0.13, height * 0.515, width * 0.16, 6, 3, (148, 163, 184), 0.6)
    for index in range(3):
        rounded(
            width * 0.60 + index * width * 0.09,
            height * 0.485,
            width * 0.05,
            8,
            4,
            (148, 163, 184),
            0.35,
        )
        rounded(
            width * 0.60 + index * width * 0.09,
            height * 0.515,
            width * 0.05,
            5,
            2.5,
            (148, 163, 184),
            0.25,
        )

    for dot in range(3):
        cx = width * (0.44 + dot * 0.06)
        alpha = 0.85 if dot == 0 else 0.28
        disc(cx, height * 0.595, 2.5, (226, 232, 240), alpha)

    # Search field and dock.
    rounded(width * 0.10, height * 0.635, width * 0.80, height * 0.058, 14, (255, 255, 255), 0.08)
    disc(width * 0.155, height * 0.664, width * 0.018, (203, 213, 225), 0.5)
    rounded(width * 0.20, height * 0.660, width * 0.30, 6, 3, (203, 213, 225), 0.35)

    rounded(width * 0.055, height * 0.865, width * 0.89, height * 0.105, 22, (255, 255, 255), 0.07)
    for index in range(4):
        cx = width * (0.175 + index * 0.216)
        cy = height * 0.917
        rounded(cx - icon / 2, cy - icon / 2, icon, icon, icon * 0.28, palette[index * 3], 0.95)
        disc(cx, cy, icon * 0.17, (255, 255, 255), 0.85)

    rounded(width * 0.38, height * 0.978, width * 0.24, 5, 2.5, (226, 232, 240), 0.75)

    frame = struct.pack("<IIII", width, height, 1, 0) + bytes(pixels)
    try:
        tmp = cache_file.with_suffix(".tmp")
        tmp.write_bytes(frame)
        tmp.replace(cache_file)
    except OSError:
        pass
    _FRAME_CACHE[key] = frame
    return frame


def png_frame() -> bytes:
    """PNG screenshot of the same synthetic screen used for the raw frame path."""
    try:
        import io

        from PIL import Image
    except ImportError:
        return PNG
    width, height = 360, 780
    raw = raw_frame(width, height)[16:]
    buffer = io.BytesIO()
    Image.frombytes("RGBA", (width, height), raw).save(buffer, format="PNG")
    return buffer.getvalue()


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print("fake adb: no command", file=sys.stderr)
        return 1

    if os.environ.get("FAKE_ADB_FAIL") == "1":
        print("error: device offline", file=sys.stderr)
        return 1

    if args[0] == "-s":
        args = args[2:]
    command = " ".join(args)

    log = os.environ.get("FAKE_ADB_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(command + "\n")

    if command.startswith("version"):
        print("Android Debug Bridge version 1.0.41")
        print("Version 34.0.4-10411341")
        return 0
    if command.startswith("devices"):
        print(os.environ.get("FAKE_ADB_DEVICES", DEVICES), end="")
        return 0
    if (
        command.startswith("connect")
        or command.startswith("pair")
        or command.startswith("disconnect")
    ):
        print(f"connected to {command.split()[-1]}")
        return 0
    if command.startswith("reconnect"):
        return 0
    if command.startswith("pull"):
        if len(args) >= 3:
            with open(args[2], "wb") as handle:
                handle.write(b"hello from phone")
        return 0
    if command.startswith("push"):
        print("1 file pushed")
        return 0
    if command.startswith("install"):
        print("Success")
        return 0

    if command.startswith("exec-out screencap -p"):
        sys.stdout.buffer.write(png_frame())
        return 0
    if command.startswith("exec-out screencap"):
        sys.stdout.buffer.write(raw_frame())
        return 0

    if command.startswith("shell"):
        body = command[len("shell") :].strip()
        print(_shell(body), end="")
        return 0

    print(f"fake adb: unsupported command: {command}", file=sys.stderr)
    return 1


def _shell(body: str) -> str:
    if body == "getprop":
        return PROPS
    if body.startswith("wm size"):
        return "Physical size: 1080x2400\n"
    if body.startswith("wm density"):
        return "Physical density: 420\n"
    if body.startswith("dumpsys battery"):
        return BATTERY
    if body.startswith("dumpsys power"):
        return "  mWakefulness=Awake\n"
    if body.startswith("dumpsys telephony.registry"):
        return os.environ.get("FAKE_CALL_DUMP", TELEPHONY_IDLE)
    if body.startswith("dumpsys notification"):
        return NOTIFICATIONS
    if body.startswith("dumpsys activity"):
        return "  mResumedActivity: ActivityRecord{1 u0 com.whatsapp/.Main t12}\n"
    if body.startswith("ip -f inet"):
        return "3: wlan0: <BROADCAST> mtu 1500\n    inet 192.168.1.77/24 brd 192.168.1.255 scope global wlan0\n"
    if body.startswith("cat /proc/uptime"):
        return "12345.67 98765.43\n"
    if body.startswith("df -k"):
        return (
            "Filesystem      1K-blocks      Used Available Use% Mounted on\n"
            "/dev/block/dm-5 115663616  56000000  59663616  49% /data\n"
        )
    if body.startswith("ls -la"):
        return LISTING
    if body.startswith("content query"):
        return SMS
    if body.startswith("pm list packages"):
        return PACKAGES
    if body.startswith("cmd -l"):
        return SHELL_COMMANDS
    if body.startswith("cmd telecom"):
        if os.environ.get("FAKE_TELECOM_FAIL") == "1":
            return "Unknown command: telecom\n"
        return ""
    if body.startswith("cmd statusbar"):
        return ""
    if body.startswith("cmd clipboard get"):
        return "Unknown command: clipboard\n"
    if body.startswith("dumpsys clipboard"):
        return "ClipData { text/plain {T:Hello from phone} }\n"
    if body.startswith("am start"):
        return "Starting: Intent { act=android.intent.action.SENDTO }\n"
    if body.startswith("monkey"):
        return "Events injected: 1\n"
    if body.startswith("rm -rf") or body.startswith("mkdir"):
        return ""
    return ""


if __name__ == "__main__":
    raise SystemExit(main())
