"""Device discovery, pairing and status endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..models import ConnectRequest, PairRequest
from ..services import device as device_service
from .context import AppContext
from .security import require_token

router = APIRouter(prefix="/devices", tags=["devices"], dependencies=[Depends(require_token)])


def _ctx(request: Request) -> AppContext:
    return request.app.state.ctx


@router.get("")
def list_devices(request: Request) -> dict[str, Any]:
    ctx = _ctx(request)
    adb_available = ctx.adb.available()
    devices = ctx.devices() if adb_available else []
    return {
        "devices": [device.as_dict() for device in devices],
        "active": ctx.active_serial,
        "adb": {
            "available": adb_available,
            "version": ctx.adb.version() if adb_available else None,
        },
    }


@router.post("/connect")
def connect_device(request: Request, payload: ConnectRequest) -> dict[str, Any]:
    ctx = _ctx(request)
    message = ctx.adb.connect(payload.address)
    ctx.capabilities.invalidate()
    return {"message": message, "devices": [device.as_dict() for device in ctx.devices()]}


@router.post("/pair")
def pair_device(request: Request, payload: PairRequest) -> dict[str, Any]:
    ctx = _ctx(request)
    message = ctx.adb.pair(payload.address, payload.code)
    return {"message": message}


@router.post("/disconnect")
def disconnect_device(request: Request, payload: ConnectRequest) -> dict[str, Any]:
    ctx = _ctx(request)
    message = ctx.adb.disconnect(payload.address)
    ctx.forget(payload.address)
    return {"message": message}


@router.post("/{serial}/select")
def select_device(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    ctx.resolve_serial(serial)
    ctx.select(serial)
    ctx.broker.publish("active", {"serial": serial})
    return {"active": serial}


@router.get("/{serial}/info")
def device_info(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    resolved = ctx.resolve_serial(serial)
    info = device_service.device_info(ctx.adb, resolved)
    return info.as_dict()


@router.get("/{serial}/capabilities")
def device_capabilities(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    resolved = ctx.resolve_serial(serial)
    caps = ctx.capabilities.get(ctx.adb, resolved, ctx.settings.scrcpy_binary)
    return caps.as_dict()


@router.get("/{serial}/status")
def device_status(request: Request, serial: str) -> dict[str, Any]:
    """Lightweight snapshot used by the UI when the event stream is idle."""
    ctx = _ctx(request)
    resolved = ctx.resolve_serial(serial)
    info = device_service.device_info(ctx.adb, resolved)
    return {
        "serial": resolved,
        "battery": info.as_dict()["battery"],
        "awake": info.awake,
        "screen": {"width": info.screen_width, "height": info.screen_height},
        "mirror": ctx.scrcpy.status(resolved),
    }


@router.get("/{serial}/adb-reconnect")
def adb_reconnect(request: Request, serial: str) -> dict[str, Any]:
    """Reconnect dropped transports; the usual fix for a wedged connection."""
    ctx = _ctx(request)
    ctx.adb.run(["reconnect", "offline"])
    return {"ok": True, "version": ctx.adb.version()}
