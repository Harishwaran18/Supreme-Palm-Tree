"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..config import Settings
from ..errors import PalmLinkError
from ..services import device as device_service
from ..services import notifications as notifications_service
from ..services import telephony
from . import routes_control, routes_data, routes_devices, ws
from .context import AppContext
from .security import (
    LocalOnlyMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
    require_token,
)

logger = logging.getLogger(__name__)

WEB_ROOT = Path(__file__).resolve().parent.parent / "web"


async def _poll_device_state(ctx: AppContext) -> None:
    """Push device, call and notification changes to connected clients."""
    previous: dict[str, Any] = {}
    ticks = 0
    while True:
        ticks += 1
        try:
            devices = await asyncio.to_thread(ctx.devices)
            snapshot = [device.as_dict() for device in devices]
            if snapshot != previous.get("devices") or ctx.active_serial != previous.get("active"):
                previous["devices"] = snapshot
                previous["active"] = ctx.active_serial
                ctx.broker.publish("devices", {"devices": snapshot, "active": ctx.active_serial})

            serial = ctx.active_serial
            ready = any(device.serial == serial and device.ready for device in devices)
            if serial and ready:
                call = await asyncio.to_thread(telephony.read_call_state, ctx.adb, serial)
                if call.as_dict() != previous.get("call"):
                    previous["call"] = call.as_dict()
                    ctx.broker.publish("call", {"serial": serial, **call.as_dict()})

                items = await asyncio.to_thread(
                    notifications_service.list_notifications, ctx.adb, serial
                )
                payload = [item.as_dict() for item in items]
                if payload != previous.get("notifications"):
                    previous["notifications"] = payload
                    ctx.broker.publish("notifications", {"serial": serial, "items": payload})

                if ticks % 6 == 0:
                    info = await asyncio.to_thread(device_service.device_info, ctx.adb, serial)
                    ctx.broker.publish("status", {"serial": serial, **info.as_dict()})
        except PalmLinkError as exc:
            logger.debug("poll failed: %s", exc.message)
        except Exception:  # the poller must never die
            logger.debug("unexpected poll error", exc_info=True)
        await asyncio.sleep(ctx.settings.poll_interval)


def create_app(
    settings: Settings | None = None,
    *,
    adb: Any | None = None,
    scrcpy: Any | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    ctx = AppContext(settings, adb=adb, scrcpy=scrcpy)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(_poll_device_state(ctx))
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            ctx.scrcpy.stop_all()

    app = FastAPI(
        title="PalmLink",
        description="Control an Android phone from a laptop over ADB.",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.ctx = ctx
    app.state.version = __version__

    app.add_middleware(LocalOnlyMiddleware, settings=settings)
    app.add_middleware(RateLimitMiddleware, limit=240)
    app.add_middleware(SecurityHeadersMiddleware)

    @app.exception_handler(PalmLinkError)
    async def _palm_error(_request: Request, exc: PalmLinkError) -> JSONResponse:
        return JSONResponse(exc.to_payload(), status_code=exc.status_code)

    @app.get("/api/v1/health", tags=["system"])
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "adb": {"available": ctx.adb.available()},
            "scrcpy": {"available": ctx.scrcpy.available()},
        }

    @app.get("/api/v1/session", tags=["system"], dependencies=[Depends(require_token)])
    def session() -> dict[str, Any]:
        return {
            "version": __version__,
            "active": ctx.active_serial,
            "file_root": settings.file_root,
            "frame_interval": settings.frame_interval,
        }

    app.include_router(routes_devices.router, prefix="/api/v1")
    app.include_router(routes_control.router, prefix="/api/v1")
    app.include_router(routes_data.router, prefix="/api/v1")
    app.include_router(ws.router, prefix="/api/v1")

    if WEB_ROOT.is_dir():
        app.mount("/", StaticFiles(directory=str(WEB_ROOT), html=True), name="web")

    return app
