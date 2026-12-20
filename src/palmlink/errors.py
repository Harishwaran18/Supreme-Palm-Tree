"""Errors that map cleanly onto HTTP responses."""

from __future__ import annotations

from collections.abc import Sequence


class PalmLinkError(Exception):
    """Base class for expected, user-facing failures."""

    status_code = 400
    code = "palmlink_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def to_payload(self) -> dict[str, str]:
        return {"error": self.code, "message": self.message}


class AdbNotFoundError(PalmLinkError):
    status_code = 503
    code = "adb_not_found"

    def __init__(self, binary: str) -> None:
        super().__init__(
            f"Could not find the '{binary}' executable. Install Android platform-tools "
            "and make sure 'adb' is on your PATH."
        )


class AdbError(PalmLinkError):
    status_code = 502
    code = "adb_error"

    def __init__(
        self,
        message: str,
        *,
        command: Sequence[str] | None = None,
        stderr: str | None = None,
    ) -> None:
        super().__init__(message)
        self.command = list(command) if command else None
        self.stderr = stderr

    def to_payload(self) -> dict[str, str]:
        payload = super().to_payload()
        if self.command:
            payload["command"] = " ".join(self.command)
        if self.stderr:
            payload["stderr"] = self.stderr
        return payload


class DeviceNotFoundError(PalmLinkError):
    status_code = 404
    code = "device_not_found"


class DeviceUnavailableError(PalmLinkError):
    status_code = 409
    code = "device_unavailable"


class UnsupportedFeatureError(PalmLinkError):
    status_code = 501
    code = "unsupported_feature"

    def __init__(self, feature: str, reason: str) -> None:
        super().__init__(f"{feature} is not available on this device: {reason}")
        self.feature = feature
        self.reason = reason

    def to_payload(self) -> dict[str, str]:
        payload = super().to_payload()
        payload["feature"] = self.feature
        return payload


class PathNotAllowedError(PalmLinkError):
    status_code = 403
    code = "path_not_allowed"


class ValidationError(PalmLinkError):
    status_code = 422
    code = "validation_error"
