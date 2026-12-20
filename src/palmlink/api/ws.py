"""WebSocket stream: device events plus live mirror frames.

Text frames carry JSON events. Binary frames are JPEG screenshots, which keeps
the protocol trivial for the browser: ``Blob`` in, ``<img>`` out.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..errors import PalmLinkError
from ..services import screen
from .context import AppContext
from .security import token_matches

logger = logging.getLogger(__name__)

router = APIRouter()


class _MirrorState:
    __slots__ = ("active", "serial")

    def __init__(self) -> None:
        self.active = False
        self.serial: str | None = None


@router.websocket("/ws")
async def websocket_stream(websocket: WebSocket) -> None:
    ctx: AppContext = websocket.app.state.ctx
    if not token_matches(websocket.query_params.get("token"), ctx.settings.token):
        await websocket.close(code=4401, reason="unauthorized")
        return

    await websocket.accept()
    queue = ctx.broker.subscribe()
    lock = asyncio.Lock()
    mirror = _MirrorState()

    async def send_json(payload: dict[str, Any]) -> None:
        async with lock:
            await websocket.send_json(payload)

    async def event_pump() -> None:
        while True:
            event = await queue.get()
            await send_json(event)

    async def frame_pump() -> None:
        while True:
            if not mirror.active or not mirror.serial:
                await asyncio.sleep(0.2)
                continue
            serial = mirror.serial
            try:
                frame = await asyncio.to_thread(
                    screen.frame_jpeg, ctx.adb, serial, ctx.settings.frame_quality
                )
                async with lock:
                    await websocket.send_bytes(frame)
            except PalmLinkError as exc:
                await send_json({"type": "mirror.error", "data": {"message": exc.message}})
                mirror.active = False
            except Exception as exc:  # keep the socket alive
                logger.debug("frame pump error: %s", exc)
                await asyncio.sleep(0.5)
            await asyncio.sleep(ctx.settings.frame_interval)

    async def command_pump() -> None:
        while True:
            message = await websocket.receive_json()
            kind = message.get("type")
            if kind == "mirror.start":
                try:
                    mirror.serial = ctx.resolve_serial(message.get("serial"))
                except PalmLinkError as exc:
                    await send_json({"type": "mirror.error", "data": exc.to_payload()})
                    continue
                mirror.active = True
                await send_json(
                    {"type": "mirror.state", "data": {"running": True, "serial": mirror.serial}}
                )
            elif kind == "mirror.stop":
                mirror.active = False
                await send_json({"type": "mirror.state", "data": {"running": False}})
            elif kind == "ping":
                await send_json({"type": "pong", "data": {}})
            else:
                await send_json({"type": "error", "data": {"message": f"unknown command '{kind}'"}})

    tasks = [
        asyncio.create_task(event_pump()),
        asyncio.create_task(frame_pump()),
        asyncio.create_task(command_pump()),
    ]
    try:
        await send_json(
            {
                "type": "hello",
                "data": {
                    "version": websocket.app.state.version,
                    "active": ctx.active_serial,
                },
            }
        )
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            with contextlib.suppress(Exception):
                task.result()
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            task.cancel()
        ctx.broker.unsubscribe(queue)
