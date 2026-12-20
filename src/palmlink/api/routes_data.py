"""Notifications, messages, files and applications."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from ..errors import ValidationError
from ..models import OpenNotificationRequest, SendMessageRequest
from ..services import apps as apps_service
from ..services import files as files_service
from ..services import messages as messages_service
from ..services import notifications as notifications_service
from .context import AppContext
from .security import require_token

router = APIRouter(prefix="/devices/{serial}", tags=["data"], dependencies=[Depends(require_token)])


def _ctx(request: Request) -> AppContext:
    return request.app.state.ctx


def _serial(request: Request, serial: str) -> str:
    return _ctx(request).resolve_serial(serial)


# -- notifications --------------------------------------------------------


@router.get("/notifications")
def list_notifications(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    items = notifications_service.list_notifications(ctx.adb, _serial(request, serial))
    return {"items": [item.as_dict() for item in items]}


@router.post("/notifications/open")
def open_notification(
    request: Request, serial: str, payload: OpenNotificationRequest
) -> dict[str, Any]:
    ctx = _ctx(request)
    notifications_service.open_app(ctx.adb, _serial(request, serial), payload.package)
    notifications_service.collapse_shade(ctx.adb, _serial(request, serial))
    return {"ok": True}


# -- messages -------------------------------------------------------------


@router.get("/messages")
def list_threads(request: Request, serial: str, limit: int = 100) -> dict[str, Any]:
    ctx = _ctx(request)
    limit = max(1, min(limit, 500))
    threads = messages_service.list_threads(ctx.adb, _serial(request, serial), limit=limit)
    return {"threads": [thread.as_dict() for thread in threads]}


@router.post("/messages")
def send_message(request: Request, serial: str, payload: SendMessageRequest) -> dict[str, Any]:
    ctx = _ctx(request)
    return messages_service.send_message(
        ctx.adb, _serial(request, serial), payload.to, payload.body
    )


# -- files ----------------------------------------------------------------


@router.get("/files")
def list_files(request: Request, serial: str, path: str | None = None) -> dict[str, Any]:
    ctx = _ctx(request)
    resolved = _serial(request, serial)
    root = ctx.settings.file_root
    target = files_service.safe_remote_path(path, root)
    entries = files_service.list_dir(ctx.adb, resolved, target, root)
    return {
        "path": target,
        "root": root,
        "parent": None if target == root else str(Path(target).parent),
        "entries": [entry.as_dict() for entry in entries],
    }


@router.get("/files/download")
def download_file(request: Request, serial: str, path: str) -> FileResponse:
    ctx = _ctx(request)
    resolved = _serial(request, serial)
    remote = files_service.safe_remote_path(path, ctx.settings.file_root)
    handle = tempfile.NamedTemporaryFile(prefix="palmlink-", delete=False)  # noqa: SIM115
    handle.close()
    local = Path(handle.name)
    try:
        files_service.pull(ctx.adb, resolved, remote, local, ctx.settings.file_root)
    except Exception:
        local.unlink(missing_ok=True)
        raise
    return FileResponse(
        local,
        filename=Path(remote).name or "download",
        background=BackgroundTask(local.unlink, missing_ok=True),
    )


@router.post("/files/upload")
def upload_file(
    request: Request,
    serial: str,
    path: str = Form(...),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    ctx = _ctx(request)
    resolved = _serial(request, serial)
    target = files_service.safe_remote_path(path, ctx.settings.file_root)
    suffix = Path(file.filename or "upload.bin").suffix
    handle = tempfile.NamedTemporaryFile(  # noqa: SIM115
        prefix="palmlink-", suffix=suffix, delete=False
    )
    try:
        while chunk := file.file.read(1024 * 1024):
            handle.write(chunk)
        handle.close()
        stored = files_service.push(
            ctx.adb, resolved, Path(handle.name), target, ctx.settings.file_root
        )
    finally:
        Path(handle.name).unlink(missing_ok=True)
    return {"ok": True, "path": stored}


@router.post("/files/mkdir")
def create_folder(request: Request, serial: str, path: str) -> dict[str, Any]:
    ctx = _ctx(request)
    target = files_service.make_dir(ctx.adb, _serial(request, serial), path, ctx.settings.file_root)
    return {"ok": True, "path": target}


@router.delete("/files")
def delete_file(request: Request, serial: str, path: str) -> dict[str, Any]:
    ctx = _ctx(request)
    target = files_service.delete(ctx.adb, _serial(request, serial), path, ctx.settings.file_root)
    return {"ok": True, "path": target}


# -- apps -----------------------------------------------------------------


@router.get("/apps")
def list_apps(request: Request, serial: str, system: bool = False) -> dict[str, Any]:
    ctx = _ctx(request)
    apps = apps_service.list_apps(ctx.adb, _serial(request, serial), include_system=system)
    return {"apps": [app.as_dict() for app in apps]}


@router.get("/apps/current")
def current_app(request: Request, serial: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return apps_service.current_app(ctx.adb, _serial(request, serial))


@router.post("/apps/{package}/launch")
def launch_app(request: Request, serial: str, package: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return apps_service.launch(ctx.adb, _serial(request, serial), package)


@router.post("/apps/{package}/stop")
def stop_app(request: Request, serial: str, package: str) -> dict[str, Any]:
    ctx = _ctx(request)
    apps_service.force_stop(ctx.adb, _serial(request, serial), package)
    return {"ok": True}


@router.delete("/apps/{package}")
def uninstall_app(request: Request, serial: str, package: str) -> dict[str, Any]:
    ctx = _ctx(request)
    return apps_service.uninstall(ctx.adb, _serial(request, serial), package)


@router.post("/apps/install")
def install_app(request: Request, serial: str, apk: UploadFile = File(...)) -> dict[str, Any]:
    ctx = _ctx(request)
    if not (apk.filename or "").endswith(".apk"):
        raise ValidationError("expected an .apk file")
    handle = tempfile.NamedTemporaryFile(  # noqa: SIM115
        prefix="palmlink-", suffix=".apk", delete=False
    )
    try:
        while chunk := apk.file.read(1024 * 1024):
            handle.write(chunk)
        handle.close()
        result = apps_service.install(ctx.adb, _serial(request, serial), Path(handle.name))
    finally:
        Path(handle.name).unlink(missing_ok=True)
    return result
