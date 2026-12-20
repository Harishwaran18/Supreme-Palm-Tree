# PalmLink

A local-first bridge between a computer and an Android phone, built on the Android Debug Bridge.

[![CI](https://github.com/Harishwaran18/Supreme-Palm-Tree/actions/workflows/ci.yml/badge.svg)](https://github.com/Harishwaran18/Supreme-Palm-Tree/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-3776ab.svg)](https://www.python.org)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![Contributor Covenant](https://img.shields.io/badge/contributor%20covenant-2.1-4baaaa.svg)](CODE_OF_CONDUCT.md)

PalmLink runs a small FastAPI server on your computer, talks to your phone over ADB, and serves a
single-page web application for screen mirroring, input injection, notifications, calls, SMS and
file transfer. There is no account, no cloud component and no telemetry: the only network peer is
the phone connected to your machine.

<p align="center">
  <img src="docs/screenshot.png" alt="PalmLink web interface mirroring an Android device" width="100%">
</p>

<p align="center">
  <sub>The interface running against a simulated device, which is how the test suite exercises the full pipeline without hardware.</sub>
</p>

---

## Table of contents

- [Overview](#overview)
- [Project status](#project-status)
- [Comparison](#comparison)
- [Features](#features)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Usage](#usage)
- [Call audio](#call-audio)
- [Configuration](#configuration)
- [HTTP API](#http-api)
- [Performance notes](#performance-notes)
- [Device compatibility](#device-compatibility)
- [Security model](#security-model)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Contributing](#contributing)
- [Roadmap](#roadmap)
- [License](#license)

## Overview

Desktop phone-integration tools generally require a vendor account and upload device data to a
remote service, and most of them ignore Linux entirely. PalmLink takes a narrower approach: it
drives the interfaces Android already exposes to a debugging host — `dumpsys`, `content`,
`cmd telecom`, `input`, `screencap`, `pm` — and renders the result in a browser. That keeps the
design auditable, portable across OEMs, and free of any dependency on a first-party desktop stack.

Two design decisions follow from that:

1. **The server is the security boundary.** It binds to loopback, requires a bearer token on every
   request, and constrains file operations to a single sandbox root.
2. **Capabilities are probed, not assumed.** Every ROM exposes a different subset of the ADB
   surface. PalmLink tests each feature on connect and reports what the connected device actually
   supports, so an unsupported feature is explained rather than silently failing.

## Project status

Version `0.1.0`, in beta. The Python package, HTTP API, web interface and test suite are complete,
and CI runs the full suite on Python 3.10 through 3.13.

**Verification.** The automated suite (101 tests) runs against a simulated `adb` binary, so it
covers command construction, output parsing, error mapping, routing, authentication and the frame
pipeline without hardware. Real-device behaviour varies by OEM and Android version; reported quirks
are catalogued in [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md), and new device reports are
welcome as issues.

## Comparison

| | PalmLink | Phone Link | Vendor suites (GlideX, DeX, Link to Windows) |
| --- | --- | --- | --- |
| License | MIT | Proprietary | Proprietary |
| Account required | No | Microsoft account | Usually a vendor account |
| Device data leaves the machine | No | Yes | Yes |
| Linux support | Yes | No | No |
| Root required | No | No | No |
| Auditable source | Yes | No | No |
| Scriptable HTTP API | Yes | No | No |
| Works with any ADB-enabled Android device | Yes | Selected models | Vendor models only |

## Features

Status values: **Stable** — covered by the test suite; **Device-dependent** — works on most ROMs,
with the probe result shown in the UI; **Optional** — requires an extra binary; **Partial** — the
platform limits what is possible over ADB.

### Display and input

| Feature | Status | Mechanism |
| --- | --- | --- |
| Browser screen mirror | Stable | `screencap` frames over WebSocket, JPEG-encoded when Pillow is present |
| Touch, swipe, scroll, drag injection | Stable | `input tap`, `input swipe`, mapped from rendered pixels to device pixels |
| Hardware keys and text input | Stable | `input keyevent`, `input text` |
| PNG screenshot | Stable | `screencap -p` |
| Native high-frame-rate mirror with audio | Optional | Launches `scrcpy` for the same device |

### Telephony

| Feature | Status | Mechanism |
| --- | --- | --- |
| Incoming call detection with caller number | Stable | `dumpsys telephony.registry` poller |
| Answer, end, mute, speaker, dial | Device-dependent | `cmd telecom` with key-event fallback |
| Call audio on the computer | Partial | Bluetooth HFP only; ADB does not carry call audio |

### Messaging and notifications

| Feature | Status | Mechanism |
| --- | --- | --- |
| Notification list, open owning app, notification shade | Stable | `dumpsys notification --noredact`, `cmd statusbar` |
| SMS threads and history | Device-dependent | `content query content://sms` |
| Compose SMS | Partial | Opens the phone's SMS app pre-filled; headless sending requires the companion app |
| Clipboard read and write | Device-dependent | `cmd clipboard` where the ROM allows shell access |

### Files and applications

| Feature | Status | Mechanism |
| --- | --- | --- |
| Browse, upload, download, delete, create directory | Stable | `adb push`, `pull`, `shell`, sandboxed to `PALMLINK_FILE_ROOT` |
| List, search, launch, force-stop apps | Stable | `pm`, `monkey`, `am` |
| Install an APK | Stable | `adb install` |

### Connectivity

| Feature | Status | Mechanism |
| --- | --- | --- |
| USB devices | Stable | `adb devices -l` |
| Wireless debugging with pairing code | Stable | `adb pair`, `adb connect` |
| Multi-device selection | Stable | Every request is serial-scoped |

## Architecture

```mermaid
flowchart LR
    subgraph Computer
        UI[Web UI<br/>same origin] -->|REST + WebSocket| API[FastAPI server]
        API --> SVC[Service layer]
        SVC --> ADB[adb client]
        SVC --> SCR[scrcpy process]
        API --> EV[Event broker]
        EV --> UI
    end
    ADB -->|USB or Wi-Fi ADB| PHONE[(Android device)]
    SCR -->|USB or Wi-Fi ADB| PHONE
```

The service layer holds all device logic; routes validate input, call a service, and translate
typed errors into HTTP status codes. The frontend is plain HTML, CSS and JavaScript served from the
same origin — no build step, no CDN, no third-party script. See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the module map and the reasoning behind it.

## Requirements

| Requirement | Notes |
| --- | --- |
| Python 3.10 or newer | 3.10–3.13 tested in CI |
| Android platform-tools | `adb` must be on `PATH`, or set `PALMLINK_ADB` |
| USB debugging enabled | See [docs/SETUP-ANDROID.md](docs/SETUP-ANDROID.md) |
| `scrcpy` | Optional; required only for the native mirror |
| `pillow` | Optional; enables JPEG frame encoding for the browser mirror |

## Installation

The setup script creates a virtual environment, installs the package and verifies your ADB setup:

```bash
git clone https://github.com/Harishwaran18/Supreme-Palm-Tree.git
cd Supreme-Palm-Tree
./scripts/setup.sh                 # Windows: .\scripts\setup.ps1
```

Manual installation, for reference:

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[jpeg]"           # keep the quotes: zsh expands [jpeg] as a glob
```

Every known installation and runtime failure is mapped to a fix in
[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Quick start

```bash
palmlink doctor                    # verify adb, scrcpy, pillow and list devices
palmlink serve --open              # start the server and open the UI
```

The terminal prints a URL containing an access token:

```
http://127.0.0.1:8765/?token=...
```

Select the device in the sidebar and press **Start mirror**. The token is generated on first run
and stored with owner-only permissions in `~/.config/palmlink/token`
(`%APPDATA%\palmlink\token` on Windows); `palmlink token` prints it again at any time.

## Usage

| Panel | What it does |
| --- | --- |
| **Mirror** | Click to tap, drag to swipe, scroll to scroll. The key bar sends back, home, recents, power and volume; the text field sends keystrokes. |
| **Calls** | Live call card with the caller number. *Answer*, *End*, *Mute* and *Speaker* use the phone's telecom service with key-event fallbacks. |
| **Notifications** | Read notifications, open the owning app, or expand the phone's shade. |
| **Messages** | Browse threads and compose a reply. Sending opens the phone's SMS app with the text pre-filled. |
| **Files** | Browse the sandbox root, upload, download and delete. Paths outside the root are rejected. |
| **Apps** | Search installed packages, launch or force-stop them. |
| **Clipboard** | Read and write the phone clipboard where the ROM permits it. |

## Call audio

Android does not route call audio over ADB, so no ADB-based tool can capture it directly. The
root-free path is Bluetooth:

1. Pair the phone with the computer as an audio device (phone → Settings → Bluetooth).
2. Select the phone as the input and output device for the call (HFP) profile on the computer.
3. Keep PalmLink open for caller identification, answer and hangup.

## Configuration

Settings are environment variables; `--host` and `--port` override their counterparts.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PALMLINK_TOKEN` | generated | API token. Set it to pin a known value. |
| `PALMLINK_HOST` | `127.0.0.1` | Bind address. |
| `PALMLINK_PORT` | `8765` | Bind port. |
| `PALMLINK_ALLOW_REMOTE` | `false` | Accept non-loopback clients. |
| `PALMLINK_ADB` | `adb` | Path to the adb binary. |
| `PALMLINK_SCRCPY` | `scrcpy` | Path to the scrcpy binary. |
| `PALMLINK_FILE_ROOT` | `/sdcard` | Sandbox root for the file browser. |
| `PALMLINK_FRAME_QUALITY` | `60` | JPEG quality for the browser mirror. |
| `PALMLINK_FRAME_INTERVAL` | `0.15` | Seconds between mirror frames. |
| `PALMLINK_POLL_INTERVAL` | `2.5` | Seconds between device state polls. |
| `PALMLINK_ADB_TIMEOUT` | `20` | adb command timeout in seconds. |

## HTTP API

The API is versioned under `/api/v1` and documented interactively at `/api/docs` while the server
runs. Every endpoint except `/api/v1/health` requires `Authorization: Bearer <token>`.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Liveness, adb and scrcpy availability |
| `GET` | `/api/v1/devices` | Connected devices and the active one |
| `POST` | `/api/v1/devices/connect` | `adb connect host:port` |
| `POST` | `/api/v1/devices/pair` | Wireless debugging pairing |
| `GET` | `/api/v1/devices/{serial}/info` | Hardware, battery, storage, network |
| `GET` | `/api/v1/devices/{serial}/capabilities` | Probed feature support |
| `POST` | `/api/v1/devices/{serial}/input/{tap,swipe,text,key}` | Input injection |
| `GET` | `/api/v1/devices/{serial}/screenshot` | PNG screenshot |
| `GET` | `/api/v1/devices/{serial}/notifications` | Current notifications |
| `GET` | `/api/v1/devices/{serial}/call` | Call state and caller number |
| `POST` | `/api/v1/devices/{serial}/call/{answer,end,mute,speaker,dial}` | Call control |
| `GET`/`POST` | `/api/v1/devices/{serial}/messages` | Threads and compose |
| `GET`/`POST`/`DELETE` | `/api/v1/devices/{serial}/files` | Browse, upload, delete |
| `GET` | `/api/v1/devices/{serial}/apps` | Installed applications |
| `POST` | `/api/v1/devices/{serial}/apps/install` | Install an APK |
| `GET`/`POST` | `/api/v1/devices/{serial}/clipboard` | Read and write the clipboard |
| `POST` | `/api/v1/devices/{serial}/shade` | Expand the notification shade |
| `POST` | `/api/v1/devices/{serial}/mirror/{start,stop}` | Native scrcpy mirror lifecycle |
| `WS` | `/api/v1/ws?token=...` | JSON events and binary JPEG frames |

## Performance notes

- **Browser mirror** throughput is bounded by `screencap` plus transport, not by the browser. The
  UI displays the live frame rate and resolution. Lower `PALMLINK_FRAME_INTERVAL` for a higher
  target rate, and `PALMLINK_FRAME_QUALITY` to reduce bandwidth.
- **Native mirror** (`scrcpy`) streams H.264 from the device and sustains 30–60 fps with audio, at
  the cost of running outside the browser.
- **Input injection** is one ADB round trip per event; no debouncing or artificial delay is added.
- **Polling** for calls and notifications runs at `PALMLINK_POLL_INTERVAL`. Reduce it if a
  sub-second notification delay matters and the device can tolerate the extra `dumpsys` calls.

## Device compatibility

PalmLink targets the standard AOSP command surface and has been developed against Android 8–14
behaviour. Known variations:

| Vendor | Notes |
| --- | --- |
| Samsung | Generally complete; some builds restrict `content://sms` for the shell user. |
| Xiaomi / Redmi / POCO | Input injection requires *USB debugging (Security settings)*. |
| Realme / OPPO / OnePlus | May require *Disable permission monitoring* for `input` to work. |
| Huawei / Honor | `cmd telecom` is often unavailable; call control falls back to key events. |
| AOSP / Pixel | Reference behaviour; all features expected to work. |

The Capabilities panel reports the probe result for the connected device, and
[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) documents the workarounds.

## Security model

PalmLink can read messages, place calls and control the screen, so it is treated as a privileged
tool rather than a convenience utility:

- Loopback binding by default; remote access requires both an explicit flag and the token.
- Constant-time token comparison, per-client rate limiting, strict Content-Security-Policy, and
  `no-store` on API responses.
- File access is confined to `PALMLINK_FILE_ROOT`, with traversal rejected before any command runs.
- No shell endpoint, no arbitrary command execution, no telemetry, and no outbound connections
  other than to the device.

The full threat model, including what PalmLink does not protect against, is in
[SECURITY.md](SECURITY.md). Report vulnerabilities privately as described there.

## Troubleshooting

| Symptom | Resolution |
| --- | --- |
| `adb: no devices found` | Enable USB debugging, accept the RSA prompt, run `palmlink doctor`. |
| Device shows `unauthorized` | Unlock the phone and accept *Allow USB debugging*. |
| Device shows `offline` | `adb kill-server && adb start-server`, then refresh. |
| Mirror is slow | Install `pillow`, or switch to the native scrcpy mirror. |
| Calls do not answer | The ROM may block `cmd telecom`; check the Capabilities panel. |
| Clipboard does nothing | Many ROMs deny clipboard access to the shell user. |
| `401 Unauthorized` | Open the tokenised URL printed at startup, or run `palmlink token`. |
| `palmlink: command not found` | Activate the virtual environment, or call `.venv/bin/palmlink`. |

The complete error catalogue is [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Development

```bash
make dev          # install with test and lint tooling
make test         # 101 tests against a simulated adb binary, no phone required
make lint         # ruff check + format check
make demo         # run the server against the simulated device
```

The suite includes a fake `adb` implementation that records every invocation, so service and route
behaviour is verified against real subprocess calls rather than mocks. [AGENTS.md](AGENTS.md)
documents repository conventions and test fixtures.

## Contributing

Contributions are welcome: bug reports, device quirks, documentation and code. Read
[CONTRIBUTING.md](CONTRIBUTING.md) first, and follow the [Code of Conduct](CODE_OF_CONDUCT.md).
Issues labelled
[`good first issue`](https://github.com/Harishwaran18/Supreme-Palm-Tree/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)
are a good entry point.

## Roadmap

- Android companion app for headless SMS sending and richer call control
- Direct `scrcpy-server` streaming into the browser (hardware H.264, 30+ fps)
- Contact name resolution for calls and messages
- Concurrent multi-device mirroring

Details and priorities are tracked in [docs/ROADMAP.md](docs/ROADMAP.md).

## License

Released under the [MIT License](LICENSE).

PalmLink is an independent project and is not affiliated with Google, Microsoft, ASUS, Samsung or
any device vendor. Android is a trademark of Google LLC.
