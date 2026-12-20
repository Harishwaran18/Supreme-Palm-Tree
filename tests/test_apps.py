from __future__ import annotations

from palmlink.services.apps import (
    current_app,
    force_stop,
    launch,
    list_apps,
    parse_packages,
    uninstall,
)

OUTPUT = """package:/data/app/~~abc/com.whatsapp-1/base.apk=com.whatsapp
package:/data/app/~~def/org.telegram.messenger-1/base.apk=org.telegram.messenger
"""


def test_parse_packages() -> None:
    apps = parse_packages(OUTPUT)
    assert [app.package for app in apps] == ["com.whatsapp", "org.telegram.messenger"]
    assert apps[0].apk_path == "/data/app/~~abc/com.whatsapp-1/base.apk"
    assert apps[0].system is False


def test_parse_packages_without_paths() -> None:
    apps = parse_packages("package:com.example\n")
    assert apps[0].apk_path is None


def test_list_apps(adb) -> None:
    apps = list_apps(adb, "R58M12345")
    assert len(apps) == 2
    assert apps[0].as_dict()["package"] == "com.whatsapp"


def test_launch(adb) -> None:
    assert launch(adb, "R58M12345", "com.whatsapp")["ok"] is True


def test_force_stop_builds_command(adb, tmp_path, monkeypatch) -> None:
    log = tmp_path / "adb.log"
    monkeypatch.setenv("FAKE_ADB_LOG", str(log))
    force_stop(adb, "R58M12345", "com.whatsapp")
    assert "shell am force-stop com.whatsapp" in log.read_text()


def test_uninstall(adb) -> None:
    assert uninstall(adb, "R58M12345", "com.whatsapp")["ok"] is False


def test_current_app(adb) -> None:
    result = current_app(adb, "R58M12345")
    assert result["package"] == "com.whatsapp"
