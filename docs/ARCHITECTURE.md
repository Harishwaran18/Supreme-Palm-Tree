# Architecture

PalmLink is a local server plus a static frontend. There is no build step for the UI, no database
and no background daemon: the process runs while you use it and exits when you stop it.

## Module map

```
src/palmlink/
├── __main__.py        CLI: serve / doctor / token
├── config.py          Settings dataclass, XDG token storage
├── errors.py          Exceptions that map 1:1 to HTTP status codes
├── models.py          Pydantic request payloads and validation
├── events.py          In-process pub/sub for WebSocket fan-out
├── adb.py             AdbClient + output parsers (devices, props)
├── api/
│   ├── app.py         App factory, lifespan, background poller
│   ├── context.py     Shared state and active-device selection rules
│   ├── security.py    Token auth, rate limit, CSP, loopback guard
│   ├── routes_devices.py
│   ├── routes_control.py
│   ├── routes_data.py
│   └── ws.py          Event pump + mirror frame pump
├── services/
│   ├── device.py      Info, battery, storage, network
│   ├── screen.py      screencap, input injection, scrcpy manager
│   ├── notifications.py
│   ├── telephony.py
│   ├── messages.py
│   ├── files.py
│   ├── apps.py
│   ├── clipboard.py
│   └── capabilities.py
└── web/               index.html, styles.css, app.js (no dependencies)
```

## Request flow

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI
    participant S as Service
    participant D as adb

    B->>A: POST /api/v1/devices/R58M12345/input/tap
    A->>A: token check, rate limit, validation
    A->>S: screen.tap(adb, serial, x, y)
    S->>D: adb -s R58M12345 shell input tap 120 340
    D-->>S: exit 0
    S-->>A: None
    A-->>B: {"ok": true}
```

Blocking `adb` calls run in FastAPI's thread pool, so the event loop stays responsive.

## Event flow

A single poller task per server process samples the active device every `PALMLINK_POLL_INTERVAL`
seconds:

```
devices() ──► changed? ──► publish("devices")
call state ──► changed? ──► publish("call")
notifications ─► changed? ► publish("notifications")
device info (every 6th tick) ► publish("status")
```

`EventBroker.publish` never blocks: a slow browser drops its oldest queued event instead of
stalling the poller. Each WebSocket connection has one event pump and one frame pump, both
serialised by an `asyncio.Lock` so JSON and binary frames never interleave mid-message.

## Mirroring: two modes

**Browser mirror (default).** The server runs `adb exec-out screencap` on demand, converts the raw
RGBA buffer to JPEG with Pillow (falling back to PNG), and pushes the bytes over the WebSocket.
Binary frames are raw JPEG, text frames are JSON events, so the client is a two-line handler.
Taps and drags are mapped from rendered pixels back to device pixels and injected with
`input tap` / `input swipe`.

- Pros: zero extra dependencies, works on every platform, no window management.
- Cons: 2–10 fps depending on the phone, no audio.
- Tuning: `PALMLINK_FRAME_QUALITY`, `PALMLINK_FRAME_INTERVAL`.

**Native mirror.** If `scrcpy` is installed, the server spawns it with the same serial. scrcpy
handles H.264 decoding in hardware, audio forwarding and 30+ fps. PalmLink tracks the process per
serial and terminates it on stop or shutdown.

## Why ADB and not a companion app?

ADB is the only interface that needs no app install, no root and no vendor SDK, and it is already
authorised by the user's USB debugging decision. Everything in this release works with a stock
phone.

The cost is that the `shell` user cannot reach some privileged APIs:

| Blocked for `shell` | Workaround |
| --- | --- |
| Sending SMS headlessly | Open the composer with the text pre-filled |
| Clipboard access | `cmd clipboard` where the ROM exposes it |
| Full notification actions | Parse `dumpsys notification`, open the app |
| Call audio routing | Bluetooth HFP pairing |

These gaps are why a companion app is on the roadmap: a small Kotlin app holding `SEND_SMS`,
`NotificationListenerService` and `InCallService` would close all four without root.

## Design decisions

- **Typed errors over booleans.** `PalmLinkError` subclasses carry their own HTTP status, so route
  handlers stay free of status-code plumbing.
- **Capability probing instead of feature flags.** OEMs differ more than Android versions do, so
  the server asks the device what it can do and the UI explains the rest.
- **Sandboxed file access.** `safe_remote_path` normalises and prefix-checks every path; `rm -rf`
  is never called on the root.
- **No shell endpoint.** PalmLink is not a remote shell. Commands are built from validated
  arguments only, never from raw client strings.
- **Token in the URL, once.** The CLI prints a URL with the token so the first load is one click;
  the UI stores it in `localStorage` and strips it from the address bar.
- **Static, dependency-free frontend.** No npm, no bundler, no supply chain. The CSP forbids
  third-party scripts, and every dynamic string is escaped before rendering.

## Failure modes

| Failure | Behaviour |
| --- | --- |
| `adb` missing | `503 adb_not_found` with install instructions |
| Device unplugged mid-stream | Frame pump reports `mirror.error`, socket stays open for reconnects |
| Device unauthorised | `409 device_unavailable` with the exact state |
| `cmd telecom` unsupported | Answer/end fall back to key events and report which strategy worked |
| Frame conversion fails | Raw path falls back to PNG automatically |
| Poller exception | Logged at debug level; the loop continues on the next tick |
