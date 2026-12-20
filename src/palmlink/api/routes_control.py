"""Input, screen, call and clipboard control."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from ..models import (
    ClipboardRequest,
    KeyRequest,
    MirrorRequest,
    ShadeRequest,
    SwipeRequest,
    TapRequest,
    TextRequest,
)
from ..services import clipboard as clipboard_service
from ..services import screen as screen_service
from ..services import telephony
from .context import AppContext
from .security import require_token

router = APIRouter(
    prefix="/devices/{serial}", tags=["control"], dependencies=[Depends(require_token)]
)


def _ctx(request: Request) -> AppContext:
    return request.app.state.ctx


def _serial(request: Request, serial: str) -> str:
    return _ctx(request).resolve_serial(serial)


# -- touch and keyboard ---------------------------------------------------


@router.post("/input/tap")
def input_tap(request: Request, serial: str, payload: TapRequest) -> dict[str, bool]:
    screen_service.tap(_ctx(request).adb, _serial(request, serial), payload.x, payload.y)
    return {"ok": True}


@router.post("/input/swipe")
def input_swipe(request: Request, serial: str, payload: SwipeRequest) -> dict[str, bool]:
    screen_service.swipe(
        _ctx(request).adb,
        _serial(request, serial),
        payload.x1,
        payload.y1,
        payload.x2,
        payload.y2,
        payload.duration_ms,
    )
    return {"ok": True}


@router.post("/input/text")
def input_text(request: Request, serial: str, payload: TextRequest) -> dict[str, bool]:
    screen_service.type_text(_ctx(request).adb, _serial(request, serial), payload.text)
    return {"ok": True}


@router.post("/input/key")
def input_key(request: Request, serial: str, payload: KeyRequest) -> dict[str, bool]:
    screen_service.press_key(_ctx(request).adb, _serial(request, serial), payload.key)
    return {"ok": True}


@router.post("/input/wake")
def input_wake(request: Request, serial: str, awake: bool = True) -> dict[str, bool]:
    screen_service.set_awake(_ctx(request).adb, _serial(request, serial), awake)
    return {"ok": True}


@router.post("/shade")
def control_shade(request: Request, serial: str, payload: ShadeRequest) -> dict[str, bool]:
    screen_service.expand_shade(_ctx(request).adb, _serial(request, serial), payload.action)
    return {"ok": True}


# -- screen ---------------------------------------------------------------


@router.get("/screenshot")
def screenshot(request: Request, serial: str) -> Response:
    png = screen_service.screenshot_png(_ctx(request).adb, _serial(request, serial))
    return Response(content=png, media_type="image/png")


@router.get("/frame")
def single_frame(request: Request, serial: str) -> Response:
    jpeg = screen_service.frame_jpeg(
        _ctx(request).adb, _serial(request, serial), _ctx(request).settings.frame_quality
    )
    return Response(content=jpeg, media_type="image/jpeg")


@router.get("/mirror")
def mirror_status(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return ctx.scrcpy.status(_serial(request, serial))


@router.post("/mirror/start")
def mirror_start(request: Request, serial: str, payload: MirrorRequest) -> dict[str, Any]:
    ctx = _ctx(request)
    resolved = _serial(request, serial)
    if payload.mode == "scrcpy":
        status = ctx.scrcpy.start(
            resolved,
            max_size=payload.max_size,
            bitrate=payload.bitrate,
            audio=payload.audio,
            record_dir=None,
        )
        return {"mode": "scrcpy", **status}
    return {"mode": "web", "running": True, "record_path": None}


@router.post("/mirror/stop")
def mirror_stop(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return {"mode": "scrcpy", **ctx.scrcpy.stop(_serial(request, serial))}


# -- calls ----------------------------------------------------------------


@router.get("/call")
def call_state(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return telephony.read_call_state(ctx.adb, _serial(request, serial)).as_dict()


@router.post("/call/answer")
def call_answer(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return telephony.answer_call(ctx.adb, _serial(request, serial))


@router.post("/call/end")
def call_end(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return telephony.end_call(ctx.adb, _serial(request, serial))


@router.post("/call/mute")
def call_mute(request: Request, serial: str, muted: bool = True) -> dict[str, Any]:
    ctx = _ctx(request)
    return telephony.set_mute(ctx.adb, _serial(request, serial), muted)


@router.post("/call/speaker")
def call_speaker(request: Request, serial: str, enabled: bool = True) -> dict[str, Any]:
    ctx = _ctx(request)
    return telephony.set_speaker(ctx.adb, _serial(request, serial), enabled)


@router.post("/call/dial")
def call_dial(request: Request, serial: str, number: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return telephony.dial(ctx.adb, _serial(request, serial), number)


# -- clipboard ------------------------------------------------------------


@router.get("/clipboard")
def clipboard_read(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return clipboard_service.get_clipboard(ctx.adb, _serial(request, serial))


@router.post("/clipboard")
def clipboard_write(request: Request, serial: str, payload: ClipboardRequest) -> dict[str, Any]:
    ctx = _ctx(request)
    return clipboard_service.set_clipboard(ctx.adb, _serial(request, serial), payload.text)
