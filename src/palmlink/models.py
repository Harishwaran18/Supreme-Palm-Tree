"""Request payloads for the HTTP API."""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

_IPV4 = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")
_HOSTNAME = re.compile(r"^[A-Za-z0-9._-]{1,253}$")


class ConnectRequest(BaseModel):
    address: str = Field(..., examples=["192.168.1.42:5555"])

    @field_validator("address")
    @classmethod
    def _validate_address(cls, value: str) -> str:
        value = value.strip()
        host, _, port = value.rpartition(":")
        if not host or not port.isdigit() or not 0 < int(port) < 65536:
            raise ValueError("expected host:port, for example 192.168.1.42:5555")
        if not (_IPV4.match(host) or _HOSTNAME.match(host)):
            raise ValueError("host must be an IPv4 address or hostname")
        return value


class PairRequest(ConnectRequest):
    code: str = Field(..., min_length=4, max_length=12, examples=["123456"])

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str) -> str:
        value = value.strip()
        if not value.isdigit():
            raise ValueError("pairing code must be numeric")
        return value


class TapRequest(BaseModel):
    x: int = Field(..., ge=0)
    y: int = Field(..., ge=0)


class SwipeRequest(BaseModel):
    x1: int = Field(..., ge=0)
    y1: int = Field(..., ge=0)
    x2: int = Field(..., ge=0)
    y2: int = Field(..., ge=0)
    duration_ms: int = Field(300, ge=50, le=5000)


class TextRequest(BaseModel):
    text: str = Field(..., max_length=1000)


class KeyRequest(BaseModel):
    key: str = Field(..., examples=["home", "back", "recents", "power", "volume_up"])


class ShadeRequest(BaseModel):
    action: Literal["expand", "collapse", "settings"]


class OpenNotificationRequest(BaseModel):
    package: str = Field(..., pattern=r"^[A-Za-z0-9_.]+$")
    notification_id: Annotated[int, Field(ge=-1)] = -1


class SendMessageRequest(BaseModel):
    to: str = Field(..., min_length=3, max_length=32)
    body: str = Field(..., min_length=1, max_length=1000)

    @field_validator("to")
    @classmethod
    def _validate_number(cls, value: str) -> str:
        cleaned = re.sub(r"[^\d+]", "", value)
        if len(cleaned.lstrip("+")) < 3:
            raise ValueError("phone number looks too short")
        return cleaned


class ClipboardRequest(BaseModel):
    text: str = Field(..., max_length=10000)


class MirrorRequest(BaseModel):
    mode: Literal["scrcpy", "web"] = "web"
    max_size: int = Field(1024, ge=240, le=2560)
    bitrate: str = Field("8M", pattern=r"^\d+[KMG]$")
    audio: bool = False
    record: bool = False
