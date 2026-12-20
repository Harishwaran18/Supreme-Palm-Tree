"""Shared server state and device selection rules."""

from __future__ import annotations

import threading

from ..adb import AdbClient, Device
from ..config import Settings
from ..errors import DeviceNotFoundError, DeviceUnavailableError
from ..events import EventBroker
from ..services.capabilities import CapabilityCache
from ..services.screen import ScrcpyManager


class AppContext:
    """Holds the long lived objects shared by every request."""

    def __init__(
        self,
        settings: Settings,
        adb: AdbClient | None = None,
        scrcpy: ScrcpyManager | None = None,
        broker: EventBroker | None = None,
    ) -> None:
        self.settings = settings
        self.adb = adb or AdbClient(settings.adb_binary, timeout=settings.adb_timeout)
        self.scrcpy = scrcpy or ScrcpyManager(settings.scrcpy_binary, settings.adb_binary)
        self.capabilities = CapabilityCache()
        self.broker = broker or EventBroker()
        self.active_serial: str | None = None
        self._lock = threading.Lock()

    # -- device selection -------------------------------------------------

    def devices(self) -> list[Device]:
        return self.adb.devices()

    def ready_devices(self) -> list[Device]:
        return [device for device in self.devices() if device.ready]

    def select(self, serial: str) -> str:
        with self._lock:
            self.active_serial = serial
        return serial

    def forget(self, serial: str) -> None:
        with self._lock:
            if self.active_serial == serial:
                self.active_serial = None

    def resolve_serial(self, serial: str | None) -> str:
        """Return a usable serial, applying the active-device rules."""
        devices = self.devices()
        if serial:
            match = next((device for device in devices if device.serial == serial), None)
            if match is None:
                raise DeviceNotFoundError(f"Device '{serial}' is not connected.")
            if not match.ready:
                raise DeviceUnavailableError(
                    f"Device '{serial}' is '{match.state}'. Accept the USB debugging prompt on "
                    "the phone, then try again."
                )
            return serial

        ready = [device for device in devices if device.ready]
        if self.active_serial:
            if any(device.serial == self.active_serial for device in ready):
                return self.active_serial
            self.forget(self.active_serial)
        if len(ready) == 1:
            return self.select(ready[0].serial)
        if not ready:
            raise DeviceUnavailableError(
                "No authorised Android device is connected. Enable USB debugging, plug in the "
                "phone, or connect over Wi-Fi."
            )
        raise DeviceUnavailableError(
            "Several devices are connected. Choose one in the device list first."
        )
