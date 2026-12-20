"""Runtime configuration and token handling."""

from __future__ import annotations

import contextlib
import os
import secrets
import stat
from dataclasses import dataclass, field
from pathlib import Path

TOKEN_ENV = "PALMLINK_TOKEN"
TOKEN_FILENAME = "token"


def config_dir() -> Path:
    """Return the per-user config directory, honouring XDG on Linux."""
    override = os.environ.get("PALMLINK_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "palmlink"


def load_or_create_token(directory: Path | None = None) -> str:
    """Read the API token from the environment or the config file, creating it once.

    The token file is written with owner-only permissions so other local users
    cannot read it. Tokens are never logged by the application.
    """
    env_token = os.environ.get(TOKEN_ENV)
    if env_token:
        return env_token.strip()

    directory = directory or config_dir()
    path = directory / TOKEN_FILENAME
    if path.is_file():
        stored = path.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    token = secrets.token_urlsafe(32)
    directory.mkdir(parents=True, exist_ok=True)
    path.write_text(token + "\n", encoding="utf-8")
    with contextlib.suppress(OSError):
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return token


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class Settings:
    """Everything the server needs to know about its environment."""

    adb_binary: str = "adb"
    scrcpy_binary: str = "scrcpy"
    host: str = "127.0.0.1"
    port: int = 8765
    token: str = field(default_factory=load_or_create_token)
    file_root: str = "/sdcard"
    adb_timeout: float = 20.0
    allow_remote: bool = False
    frame_quality: int = 60
    frame_interval: float = 0.15
    poll_interval: float = 2.5

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            adb_binary=os.environ.get("PALMLINK_ADB", "adb"),
            scrcpy_binary=os.environ.get("PALMLINK_SCRCPY", "scrcpy"),
            host=os.environ.get("PALMLINK_HOST", "127.0.0.1"),
            port=int(os.environ.get("PALMLINK_PORT", "8765")),
            token=load_or_create_token(),
            file_root=os.environ.get("PALMLINK_FILE_ROOT", "/sdcard"),
            adb_timeout=_env_float("PALMLINK_ADB_TIMEOUT", 20.0),
            allow_remote=_env_bool("PALMLINK_ALLOW_REMOTE", False),
            frame_quality=int(os.environ.get("PALMLINK_FRAME_QUALITY", "60")),
            frame_interval=_env_float("PALMLINK_FRAME_INTERVAL", 0.15),
            poll_interval=_env_float("PALMLINK_POLL_INTERVAL", 2.5),
        )

    @property
    def is_loopback(self) -> bool:
        return self.host in {"127.0.0.1", "localhost", "::1"}
