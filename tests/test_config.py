from __future__ import annotations

import stat

from palmlink.config import Settings, load_or_create_token


def test_token_is_created_once_and_private(tmp_path) -> None:
    token = load_or_create_token(tmp_path)
    assert len(token) >= 32
    path = tmp_path / "token"
    assert path.read_text(encoding="utf-8").strip() == token
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert load_or_create_token(tmp_path) == token


def test_environment_token_wins(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PALMLINK_TOKEN", "token-from-env")
    assert load_or_create_token(tmp_path) == "token-from-env"
    assert not (tmp_path / "token").exists()


def test_settings_from_env(monkeypatch) -> None:
    monkeypatch.setenv("PALMLINK_PORT", "9999")
    monkeypatch.setenv("PALMLINK_ALLOW_REMOTE", "true")
    monkeypatch.setenv("PALMLINK_TOKEN", "abc")
    settings = Settings.from_env()
    assert settings.port == 9999
    assert settings.allow_remote is True
    assert settings.token == "abc"
    assert settings.is_loopback is True


def test_non_loopback_detection() -> None:
    assert Settings(token="x", host="0.0.0.0").is_loopback is False
    assert Settings(token="x", host="localhost").is_loopback is True
