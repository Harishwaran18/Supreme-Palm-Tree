from __future__ import annotations

from fastapi.testclient import TestClient

from palmlink.api.app import create_app

SERIAL = "R58M12345"


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["adb"]["available"] is True


def test_devices_requires_token(settings, adb) -> None:
    app = create_app(settings, adb=adb)
    with TestClient(app) as anonymous:
        response = anonymous.get("/api/v1/devices")
    assert response.status_code == 401


def test_wrong_token_is_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/devices", headers={"Authorization": "Bearer wrong"})
    assert response.status_code == 401


def test_list_devices(client: TestClient) -> None:
    body = client.get("/api/v1/devices").json()
    assert len(body["devices"]) == 3
    assert body["adb"]["version"] == "1.0.41"
    assert {device["state"] for device in body["devices"]} == {"device", "unauthorized"}


def test_connect_device(client: TestClient) -> None:
    response = client.post("/api/v1/devices/connect", json={"address": "192.168.1.50:5555"})
    assert response.status_code == 200
    assert "connected" in response.json()["message"]


def test_connect_rejects_bad_address(client: TestClient) -> None:
    assert client.post("/api/v1/devices/connect", json={"address": "nope"}).status_code == 422


def test_pair_device(client: TestClient) -> None:
    response = client.post(
        "/api/v1/devices/pair", json={"address": "192.168.1.50:37123", "code": "123456"}
    )
    assert response.status_code == 200


def test_device_info(client: TestClient) -> None:
    body = client.get(f"/api/v1/devices/{SERIAL}/info").json()
    assert body["model"] == "SM-G973F"
    assert body["battery"]["level"] == 76
    assert body["screen_width"] == 1080


def test_unknown_device_returns_404(client: TestClient) -> None:
    assert client.get("/api/v1/devices/nope/info").status_code == 404


def test_unauthorized_device_returns_409(client: TestClient) -> None:
    assert client.get("/api/v1/devices/emulator-5554/info").status_code == 409


def test_capabilities(client: TestClient) -> None:
    body = client.get(f"/api/v1/devices/{SERIAL}/capabilities").json()
    assert body["notifications"] is True
    assert body["sms_read"] is True
    assert body["call_control"] is True
    assert body["scrcpy"] is False
    assert any("Bluetooth" in note for note in body["notes"])


def test_select_device_sets_active(client: TestClient) -> None:
    assert client.post(f"/api/v1/devices/{SERIAL}/select").json()["active"] == SERIAL
    assert client.get("/api/v1/session").json()["active"] == SERIAL


def test_status(client: TestClient) -> None:
    body = client.get(f"/api/v1/devices/{SERIAL}/status").json()
    assert body["battery"]["level"] == 76
    assert body["mirror"]["running"] is False


def test_screenshot_returns_png(client: TestClient) -> None:
    response = client.get(f"/api/v1/devices/{SERIAL}/screenshot")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")


def test_frame_returns_jpeg(client: TestClient) -> None:
    response = client.get(f"/api/v1/devices/{SERIAL}/frame")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content.startswith(b"\xff\xd8")


def test_input_tap_and_key(client: TestClient) -> None:
    assert (
        client.post(f"/api/v1/devices/{SERIAL}/input/tap", json={"x": 5, "y": 6}).status_code == 200
    )
    assert (
        client.post(f"/api/v1/devices/{SERIAL}/input/key", json={"key": "home"}).status_code == 200
    )
    assert (
        client.post(f"/api/v1/devices/{SERIAL}/input/text", json={"text": "hi"}).status_code == 200
    )
    bad = client.post(f"/api/v1/devices/{SERIAL}/input/key", json={"key": "nope"})
    assert bad.status_code == 400
    assert bad.json()["error"] == "palmlink_error"


def test_input_validation(client: TestClient) -> None:
    assert (
        client.post(f"/api/v1/devices/{SERIAL}/input/tap", json={"x": -1, "y": 0}).status_code
        == 422
    )


def test_shade(client: TestClient) -> None:
    response = client.post(f"/api/v1/devices/{SERIAL}/shade", json={"action": "expand"})
    assert response.status_code == 200


def test_mirror_web_mode(client: TestClient) -> None:
    body = client.post(f"/api/v1/devices/{SERIAL}/mirror/start", json={"mode": "web"}).json()
    assert body["running"] is True
    assert client.post(f"/api/v1/devices/{SERIAL}/mirror/stop").json()["running"] is False


def test_mirror_native_unavailable(client: TestClient) -> None:
    response = client.post(f"/api/v1/devices/{SERIAL}/mirror/start", json={"mode": "scrcpy"})
    assert response.status_code == 501
    assert response.json()["feature"] == "Native mirror"


def test_call_endpoints(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_CALL_DUMP", "  mCallState=1\n  mCallIncomingNumber=+919000000000\n")
    body = client.get(f"/api/v1/devices/{SERIAL}/call").json()
    assert body["state"] == "ringing"
    assert body["number"] == "+919000000000"
    assert client.post(f"/api/v1/devices/{SERIAL}/call/answer").json()["ok"] is True
    assert client.post(f"/api/v1/devices/{SERIAL}/call/end").json()["ok"] is True
    assert client.post(f"/api/v1/devices/{SERIAL}/call/mute?muted=true").json()["ok"] is True


def test_notifications(client: TestClient) -> None:
    body = client.get(f"/api/v1/devices/{SERIAL}/notifications").json()
    assert len(body["items"]) == 2
    assert body["items"][0]["package"] == "com.google.android.dialer"
    assert (
        client.post(
            f"/api/v1/devices/{SERIAL}/notifications/open", json={"package": "com.whatsapp"}
        ).status_code
        == 200
    )


def test_notifications_reject_bad_package(client: TestClient) -> None:
    response = client.post(
        f"/api/v1/devices/{SERIAL}/notifications/open", json={"package": "com.whatsapp; rm -rf /"}
    )
    assert response.status_code == 422


def test_messages(client: TestClient) -> None:
    body = client.get(f"/api/v1/devices/{SERIAL}/messages").json()
    assert len(body["threads"]) == 2
    sent = client.post(
        f"/api/v1/devices/{SERIAL}/messages", json={"to": "+91 98765 43210", "body": "Hi"}
    ).json()
    assert sent["method"] == "compose"


def test_files_listing_and_download(client: TestClient) -> None:
    body = client.get(f"/api/v1/devices/{SERIAL}/files").json()
    assert body["path"] == "/sdcard"
    assert any(entry["name"] == "notes.txt" for entry in body["entries"])

    download = client.get(
        f"/api/v1/devices/{SERIAL}/files/download", params={"path": "/sdcard/notes.txt"}
    )
    assert download.status_code == 200
    assert download.content == b"hello from phone"


def test_files_reject_traversal(client: TestClient) -> None:
    response = client.get(f"/api/v1/devices/{SERIAL}/files", params={"path": "/sdcard/../../etc"})
    assert response.status_code == 403
    assert response.json()["error"] == "path_not_allowed"


def test_files_mkdir_and_delete(client: TestClient) -> None:
    assert (
        client.post(
            f"/api/v1/devices/{SERIAL}/files/mkdir", params={"path": "/sdcard/New"}
        ).status_code
        == 200
    )
    assert (
        client.request(
            "DELETE", f"/api/v1/devices/{SERIAL}/files", params={"path": "/sdcard/New"}
        ).status_code
        == 200
    )


def test_files_upload(client: TestClient) -> None:
    response = client.post(
        f"/api/v1/devices/{SERIAL}/files/upload",
        data={"path": "/sdcard/upload.txt"},
        files={"file": ("upload.txt", b"payload", "text/plain")},
    )
    assert response.status_code == 200
    assert response.json()["path"] == "/sdcard/upload.txt"


def test_apps(client: TestClient) -> None:
    body = client.get(f"/api/v1/devices/{SERIAL}/apps").json()
    assert len(body["apps"]) == 2
    assert client.post(f"/api/v1/devices/{SERIAL}/apps/com.whatsapp/launch").json()["ok"] is True
    assert client.post(f"/api/v1/devices/{SERIAL}/apps/com.whatsapp/stop").status_code == 200
    assert client.get(f"/api/v1/devices/{SERIAL}/apps/current").json()["package"] == "com.whatsapp"


def test_clipboard(client: TestClient) -> None:
    body = client.get(f"/api/v1/devices/{SERIAL}/clipboard").json()
    assert body["ok"] is True
    assert "Hello from phone" in body["text"]


def test_websocket_streams_hello_and_frames(client: TestClient) -> None:
    with client.websocket_connect("/api/v1/ws?token=test-token-0123456789") as socket:
        hello = socket.receive_json()
        assert hello["type"] == "hello"
        socket.send_json({"type": "mirror.start", "serial": SERIAL})
        saw_state = False
        saw_frame = False
        for _ in range(20):
            message = socket.receive()
            if message.get("bytes"):
                saw_frame = True
                break
            payload = message.get("text") or ""
            if "mirror.state" in payload:
                saw_state = True
            if saw_frame:
                break
        assert saw_state or saw_frame
        assert saw_frame


def test_websocket_rejects_bad_token(client: TestClient) -> None:
    import pytest
    from starlette.websockets import WebSocketDisconnect

    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/api/v1/ws?token=nope") as socket,
    ):
        socket.receive_json()


def test_static_ui_is_served(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "PalmLink" in response.text
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_openapi_available(client: TestClient) -> None:
    assert client.get("/api/openapi.json").status_code == 200
