"""Thin, testable wrapper around the Android Debug Bridge command line tool.

Nothing in this module parses phone UI. It only turns ``adb`` invocations into
Python values and raises typed errors, which keeps the rest of the codebase free
of subprocess plumbing.
"""

from __future__ import annotations

import shlex
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .errors import AdbError, AdbNotFoundError, DeviceUnavailableError

# States reported by ``adb devices``; anything else is treated as unknown.
KNOWN_STATES = frozenset(
    {
        "device",
        "offline",
        "unauthorized",
        "authorizing",
        "connecting",
        "bootloader",
        "recovery",
        "sideload",
        "rescue",
        "host",
    }
)


@dataclass(frozen=True, slots=True)
class Device:
    """A single entry from ``adb devices -l``."""

    serial: str
    state: str
    model: str | None = None
    product: str | None = None
    device: str | None = None
    transport_id: str | None = None

    @property
    def ready(self) -> bool:
        """True when the device is authorised and usable."""
        return self.state == "device"

    @property
    def kind(self) -> str:
        return "network" if ":" in self.serial else "usb"

    @property
    def label(self) -> str:
        name = self.model or self.device or self.serial
        return name.replace("_", " ")

    def as_dict(self) -> dict[str, str | bool | None]:
        return {
            "serial": self.serial,
            "state": self.state,
            "ready": self.ready,
            "kind": self.kind,
            "label": self.label,
            "model": self.model,
            "product": self.product,
            "device": self.device,
            "transport_id": self.transport_id,
        }


def parse_devices(output: str) -> list[Device]:
    """Parse the human readable output of ``adb devices -l``.

    Lines look like::

        R58M12345   device usb:1-1 product:beyond1q model:SM_G973F transport_id:3
    """
    devices: list[Device] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        if state not in KNOWN_STATES:
            continue
        attrs: dict[str, str] = {}
        for token in parts[2:]:
            key, sep, value = token.partition(":")
            if sep:
                attrs[key] = value
        devices.append(
            Device(
                serial=serial,
                state=state,
                model=attrs.get("model"),
                product=attrs.get("product"),
                device=attrs.get("device"),
                transport_id=attrs.get("transport_id"),
            )
        )
    return devices


def parse_props(output: str) -> dict[str, str]:
    """Parse ``getprop`` output of the form ``[key]: [value]``."""
    props: dict[str, str] = {}
    for raw in output.splitlines():
        line = raw.strip()
        if not line.startswith("[") or "]:" not in line:
            continue
        key, _, value = line.partition("]:")
        props[key.lstrip("[").strip()] = value.strip().lstrip("[").rstrip("]")
    return props


class AdbClient:
    """Synchronous ADB client.

    Calls are blocking and are expected to be executed from a worker thread by
    the API layer, so this class stays simple and dependency free.
    """

    def __init__(self, binary: str = "adb", timeout: float = 20.0) -> None:
        self.binary = binary
        self.timeout = timeout

    # -- process plumbing -------------------------------------------------

    def resolve(self) -> str:
        candidate = self.binary
        if Path(candidate).expanduser().is_file():
            return str(Path(candidate).expanduser())
        found = shutil.which(candidate)
        if not found:
            raise AdbNotFoundError(candidate)
        return found

    def available(self) -> bool:
        try:
            self.resolve()
        except AdbNotFoundError:
            return False
        return True

    def run(
        self,
        args: Sequence[str],
        *,
        serial: str | None = None,
        timeout: float | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        command = [self.resolve()]
        if serial:
            command += ["-s", serial]
        command += list(args)
        try:
            proc = subprocess.run(
                command,
                capture_output=True,
                timeout=timeout or self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise AdbError(
                f"adb timed out after {timeout or self.timeout:.0f}s",
                command=command,
            ) from exc
        except OSError as exc:  # pragma: no cover - depends on host setup
            raise AdbError(str(exc), command=command) from exc

        if check and proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", "replace").strip()
            raise AdbError(
                stderr or f"adb exited with status {proc.returncode}",
                command=command,
                stderr=stderr,
            )
        return proc

    # -- device discovery -------------------------------------------------

    def version(self) -> str:
        out = self.run(["version"]).stdout.decode("utf-8", "replace")
        for line in out.splitlines():
            if line.startswith("Android Debug Bridge version"):
                return line.split("version", 1)[1].strip()
        return out.strip().splitlines()[0] if out.strip() else "unknown"

    def devices(self) -> list[Device]:
        out = self.run(["devices", "-l"]).stdout.decode("utf-8", "replace")
        return parse_devices(out)

    def get_device(self, serial: str) -> Device:
        for device in self.devices():
            if device.serial == serial:
                return device
        raise DeviceUnavailableError(f"Device '{serial}' is not connected.")
        # pragma: no cover - unreachable, keeps type checkers quiet

    def connect(self, address: str) -> str:
        out = self.run(["connect", address], timeout=max(self.timeout, 30)).stdout
        return out.decode("utf-8", "replace").strip()

    def pair(self, address: str, code: str) -> str:
        out = self.run(["pair", address, code], timeout=max(self.timeout, 60)).stdout
        return out.decode("utf-8", "replace").strip()

    def disconnect(self, address: str | None = None) -> str:
        args = ["disconnect"] + ([address] if address else [])
        out = self.run(args).stdout
        return out.decode("utf-8", "replace").strip()

    # -- command execution ------------------------------------------------

    def shell(self, serial: str, *args: str, timeout: float | None = None) -> str:
        """Run a device shell command where each argument is already safe."""
        proc = self.run(["shell", *args], serial=serial, timeout=timeout)
        return proc.stdout.decode("utf-8", "replace")

    def shell_str(self, serial: str, command: str, *, timeout: float | None = None) -> str:
        """Run a raw shell string; the caller is responsible for quoting."""
        proc = self.run(["shell", command], serial=serial, timeout=timeout)
        return proc.stdout.decode("utf-8", "replace")

    def exec_out(self, serial: str, *args: str, timeout: float | None = None) -> bytes:
        """Run ``adb exec-out`` and return raw bytes (used for screenshots)."""
        proc = self.run(["exec-out", *args], serial=serial, timeout=timeout)
        return proc.stdout

    def push(self, serial: str, local: Path, remote: str) -> str:
        proc = self.run(["push", str(local), remote], serial=serial, timeout=max(self.timeout, 120))
        return proc.stdout.decode("utf-8", "replace").strip()

    def pull(self, serial: str, remote: str, local: Path) -> str:
        proc = self.run(["pull", remote, str(local)], serial=serial, timeout=max(self.timeout, 120))
        return proc.stdout.decode("utf-8", "replace").strip()

    def install(self, serial: str, local: Path, *, replace: bool = True) -> str:
        args = ["install"] + (["-r"] if replace else []) + [str(local)]
        proc = self.run(args, serial=serial, timeout=max(self.timeout, 180))
        return proc.stdout.decode("utf-8", "replace").strip()

    # -- helpers ----------------------------------------------------------

    def props(self, serial: str) -> dict[str, str]:
        return parse_props(self.shell(serial, "getprop", timeout=max(self.timeout, 30)))

    def screen_size(self, serial: str) -> tuple[int, int]:
        out = self.shell(serial, "wm", "size")
        # Physical size wins over the "Override size" line when both are present.
        for line in out.splitlines():
            if "Physical size:" in line:
                value = line.split(":", 1)[1].strip()
                width, _, height = value.partition("x")
                return int(width), int(height)
        for line in out.splitlines():
            if "Override size:" in line:
                value = line.split(":", 1)[1].strip()
                width, _, height = value.partition("x")
                return int(width), int(height)
        return 1080, 2400

    def screen_density(self, serial: str) -> int:
        out = self.shell(serial, "wm", "density")
        for line in out.splitlines():
            if "Physical density:" in line:
                try:
                    return int(line.split(":", 1)[1].strip())
                except ValueError:
                    break
        return 420


def quote_text(text: str) -> str:
    """Escape text for ``input text``, which needs spaces as ``%s``."""
    escaped = text.replace(" ", "%s")
    return shlex.quote(escaped)
