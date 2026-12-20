from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

FAKE_ADB = Path(__file__).with_name("fake_adb.py")
TOKEN = "test-token-0123456789"


@pytest.fixture(scope="session", autouse=True)
def _executable() -> None:
    FAKE_ADB.chmod(0o755)


@pytest.fixture
def adb():
    from palmlink.adb import AdbClient

    return AdbClient(binary=str(FAKE_ADB), timeout=15)


@pytest.fixture
def settings():
    from palmlink.config import Settings

    return Settings(
        adb_binary=str(FAKE_ADB),
        scrcpy_binary="scrcpy-not-installed",
        token=TOKEN,
        poll_interval=3600.0,
        frame_interval=0.01,
    )


@pytest.fixture
def client(settings, adb):
    from fastapi.testclient import TestClient

    from palmlink.api.app import create_app

    app = create_app(settings, adb=adb)
    with TestClient(app) as test_client:
        test_client.headers.update({"Authorization": f"Bearer {TOKEN}"})
        yield test_client


@pytest.fixture
def clean_env(monkeypatch):
    for name in ("FAKE_ADB_FAIL", "FAKE_TELECOM_FAIL", "FAKE_CALL_DUMP", "FAKE_ADB_DEVICES"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path, monkeypatch):
    monkeypatch.setenv("PALMLINK_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.delenv("PALMLINK_TOKEN", raising=False)
    yield
    os.environ.pop("PALMLINK_TOKEN", None)
