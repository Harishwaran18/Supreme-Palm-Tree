# Roadmap

Priorities are ordered by user impact. Nothing here is a promise; discuss in an issue before
starting large work.

## Next

### 1. Android companion app

A small Kotlin app that closes the gaps the `shell` user cannot reach:

- `SEND_SMS` for headless message sending with delivery reports.
- `NotificationListenerService` for real notification actions, dismiss and history.
- `InCallService` + `TelecomManager` for reliable answer/end and richer call state.
- Optional: contact names for calls and threads.

Transport: localhost WebSocket from the phone to the laptop (over USB reverse tether with
`adb reverse tcp:8766 tcp:8766`), authenticated with a pairing code.

### 2. True video streaming in the browser

Replace the screenshot loop with `scrcpy-server`:

- Push `scrcpy-server.jar` with `adb push`, start it with `app_process`.
- Receive H.264 over a local socket.
- Decode in the browser with WebCodecs and paint to a canvas, or mux to fMP4 for MediaSource.

Expected result: 30–60 fps, audio, and much lower CPU on the phone.

### 3. Contact names

Resolve numbers through `content query --uri content://com.android.contacts/data/phones` when the
ROM allows it, otherwise through the companion app.

## Later

- Multi-device dashboard (mirror two phones side by side).
- Drag-and-drop file upload onto the mirror.
- Clipboard sync in both directions with a user toggle.
- Notification rules: mute a package on the laptop only.
- Keyboard shortcut map (Ctrl+Back, Ctrl+H, …).
- Session recording of the mirror to MP4 (already possible via scrcpy `--record`).
- Windows tray app and macOS menu bar wrapper.
- i18n: Tamil, Hindi, German, Spanish.

## Explicitly out of scope

- Root-only features.
- Bypassing lock screens or device encryption.
- Cloud relay or accounts. PalmLink stays local.
- Anything that requires shipping a proprietary SDK.
