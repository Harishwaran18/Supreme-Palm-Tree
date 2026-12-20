#!/usr/bin/env python3
"""A deterministic stand-in for the real ``adb`` binary, used by the test suite."""

from __future__ import annotations

import base64
import os
import struct
import sys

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


def raw_frame(width: int = 360, height: int = 780) -> bytes:
    """Draw a plausible looking home screen so the mirror pipeline is visible."""
    key = (width, height)
    if key in _FRAME_CACHE:
        return _FRAME_CACHE[key]
    pixels = bytearray(width * height * 4)
    icons = [
        (0.12, 0.16, (91, 140, 255)),
        (0.37, 0.16, (34, 211, 238)),
        (0.62, 0.16, (52, 211, 153)),
        (0.87, 0.16, (251, 191, 36)),
        (0.12, 0.36, (248, 113, 113)),
        (0.37, 0.36, (167, 139, 250)),
        (0.62, 0.36, (56, 189, 248)),
        (0.87, 0.36, (244, 114, 182)),
    ]
    icon_radius = width * 0.09
    for y in range(height):
        shade = 1 - y / height
        base = (
            int(16 + 10 * shade),
            int(21 + 12 * shade),
            int(33 + 18 * shade),
        )
        row = y * width * 4
        for x in range(width):
            index = row + x * 4
            pixels[index : index + 4] = bytes((*base, 255))

    def fill(cx: float, cy: float, radius: float, color: tuple[int, int, int]) -> None:
        left, right = max(0, int(cx - radius)), min(width, int(cx + radius))
        top, bottom = max(0, int(cy - radius)), min(height, int(cy + radius))
        for y in range(top, bottom):
            for x in range(left, right):
                if (x - cx) ** 2 + (y - cy) ** 2 <= radius**2:
                    index = (y * width + x) * 4
                    pixels[index : index + 4] = bytes((*color, 255))

    for fx, fy, color in icons:
        fill(width * fx, height * fy, icon_radius, color)

    # Status bar, dock and navigation pill.
    fill(width * 0.5, height * 0.02, width * 0.06, (60, 70, 92))
    for fx in (0.22, 0.44, 0.66, 0.88):
        fill(width * fx, height * 0.92, width * 0.07, (58, 74, 104))
    fill(width * 0.5, height * 0.985, width * 0.12, (150, 165, 190))

    header = struct.pack("<IIII", width, height, 1, 1)
    frame = header + bytes(pixels)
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
