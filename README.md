# PalmLink

**Control your Android phone from your laptop — screen mirroring, notifications, calls, SMS and files, all over ADB.**

[![CI](https://github.com/Harishwaran18/Supreme-Palm-Tree/actions/workflows/ci.yml/badge.svg)](https://github.com/Harishwaran18/Supreme-Palm-Tree/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab.svg)](https://www.python.org)
[![Code of Conduct](https://img.shields.io/badge/Contributor%20Covenant-2.1-4baaaa.svg)](CODE_OF_CONDUCT.md)

PalmLink is a self-hosted alternative to Phone Link and vendor mirroring tools. It runs a small
server on your computer, talks to your phone through Android's own debug bridge, and gives you a
single local web app for everything you normally reach for your phone to do.

![PalmLink controlling a phone](docs/screenshot.png)

> The screenshot above runs in demo mode with a simulated device, which is how the test suite
> exercises the full pipeline without real hardware.

---

## Why another phone bridge?

| | PalmLink | Phone Link | Vendor tools (GlideX, DeX…) |
| --- | --- | --- | --- |
| Open source | ✅ MIT | ❌ | ❌ |
| Account / cloud required | ❌ never | ✅ Microsoft account | ✅ usually |
| Works on Linux | ✅ | ❌ | ❌ |
| Works with any Android 7+ | ✅ | mostly Samsung/Honor | vendor only |
| Root required | ❌ | ❌ | ❌ |
| You can read and audit the code | ✅ | ❌ | ❌ |

Everything stays on your machine. PalmLink has no telemetry, no analytics and no outbound
connections except to the phone you plug in.

## Features

| Capability | Status | How it works |
| --- | --- | --- |
| Live screen mirror + touch control in the browser | ✅ | `screencap` frames over WebSocket, `input tap/swipe` back |
| Native high-FPS mirror with audio (optional) | ✅ when `scrcpy` is installed | launches a scrcpy window for the same device |
| Notifications list, open-in-app, notification shade | ✅ | `dumpsys notification --noredact`, `cmd statusbar` |
| Incoming call detection with caller number | ✅ | `dumpsys telephony.registry` poller |
| Answer / end / mute / speaker / dial | ✅ best effort | `cmd telecom`, key-event fallbacks |
| Call audio on the laptop | ⚠️ via Bluetooth HFP | Android does not route call audio over ADB |
| SMS history and threads | ✅ on most devices | `content query content://sms` |
| Send SMS | ⚠️ composer mode | needs the companion app for headless sending |
| File browser, upload, download, delete | ✅ | `adb push/pull`, sandboxed to `/sdcard` |
| App list, launch, force-stop, install APK | ✅ | `pm`, `monkey`, `am` |
| Clipboard read/write | ⚠️ ROM dependent | `cmd clipboard` when available |
| Hardware keys, text input, screenshots | ✅ | `input keyevent/text`, `screencap -p` |
| Wireless ADB with pairing code | ✅ | `adb pair`, `adb connect` |

PalmLink probes every device on connect and shows exactly which capabilities are available, so a
missing feature is explained instead of failing silently.

## How it works

```mermaid
flowchart LR
    subgraph Laptop
        UI[Web UI<br/>localhost] -->|REST + WebSocket| API[FastAPI server]
        API --> SVC[Service layer]
        SVC --> ADB[adb client]
        SVC --> SCR[scrcpy window]
        API --> EV[Event broker]
        EV --> UI
    end
    ADB -->|USB or Wi-Fi ADB| PHONE[(Android phone)]
    SCR -->|USB or Wi-Fi ADB| PHONE
```

The server binds to `127.0.0.1` by default, requires a bearer token on every API call, and the
browser UI is served from the same origin. No third-party JavaScript, no CDN, strict CSP.

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the module map and design decisions.

## Requirements

- Python 3.10 or newer
- Android platform-tools (`adb`) on your `PATH`
- A phone with **USB debugging** enabled — see [docs/SETUP-ANDROID.md](docs/SETUP-ANDROID.md)
- Optional: [`scrcpy`](https://github.com/Genymobile/scrcpy) for the native mirror window
- Optional: `pillow` for fast JPEG frame encoding

## Install

One command creates the virtual environment, installs PalmLink and checks your adb setup:

```bash
git clone https://github.com/Harishwaran18/Supreme-Palm-Tree.git
cd Supreme-Palm-Tree
./scripts/setup.sh               # Windows: .\scripts\setup.ps1
```

Prefer to do it by hand? The same steps, in full:

```bash
python3 -m venv .venv            # Linux/macOS need python3-venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e ".[jpeg]"         # keep the quotes: zsh expands [jpeg] otherwise
```

Every install-time and runtime error we know about is mapped to a fix in
[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Run

```bash
palmlink doctor      # check adb, scrcpy, pillow and connected devices
palmlink serve --open
```

The terminal prints a URL that already contains your access token:

```
http://127.0.0.1:8765/?token=…
```

Open it, pick your phone in the sidebar, and press **Start mirror**.

The token is generated once and stored with owner-only permissions in
`~/.config/palmlink/token` (`%APPDATA%\palmlink\token` on Windows). Print it again any time with
`palmlink token`.

## Using it

1. **Mirror and control** — press *Start mirror*. Click to tap, drag to swipe, scroll to scroll.
   Use the key bar for back/home/recents/power/volume, or type into the text box to send keystrokes.
2. **Calls** — the call card updates live. *Answer*, *End*, *Mute* and *Speaker* map onto the
   phone's telecom service, with key-event fallbacks for older Android versions.
3. **Notifications** — read, open the owning app, or expand the phone's shade.
4. **Messages** — browse threads, then compose. Sending opens the phone's SMS app with your text
   pre-filled (headless sending needs the companion app — see the roadmap).
5. **Files** — browse `/sdcard`, upload, download and delete. Path traversal outside the sandbox
   root is rejected by the server.
6. **Apps** — search installed packages, launch or force-stop them.

### Hearing call audio on the laptop

Android never routes call audio over ADB. The reliable, root-free path is Bluetooth:

1. Pair your phone with your laptop as an audio device (phone → Settings → Bluetooth → your laptop).
2. On the laptop, select the phone as the input/output for the call profile (HFP).
3. Keep PalmLink open for caller ID, answer and hangup.

## Configuration

All settings are environment variables; flags override the host and port.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PALMLINK_TOKEN` | generated | API token. Set it to pin a known value. |
| `PALMLINK_HOST` | `127.0.0.1` | Bind address. |
| `PALMLINK_PORT` | `8765` | Bind port. |
| `PALMLINK_ALLOW_REMOTE` | `false` | Allow non-loopback clients. |
| `PALMLINK_ADB` | `adb` | Path to the adb binary. |
| `PALMLINK_SCRCPY` | `scrcpy` | Path to the scrcpy binary. |
| `PALMLINK_FILE_ROOT` | `/sdcard` | Sandbox root for the file browser. |
| `PALMLINK_FRAME_QUALITY` | `60` | JPEG quality for the browser mirror. |
| `PALMLINK_FRAME_INTERVAL` | `0.15` | Seconds between mirror frames. |
| `PALMLINK_POLL_INTERVAL` | `2.5` | Seconds between device state polls. |
| `PALMLINK_ADB_TIMEOUT` | `20` | adb command timeout in seconds. |

## API

The HTTP API is versioned under `/api/v1` and documented at `/api/docs` while the server runs.
Every endpoint except `/api/v1/health` requires `Authorization: Bearer <token>`.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Liveness, adb and scrcpy availability |
| `GET` | `/api/v1/devices` | Connected devices and the active one |
| `POST` | `/api/v1/devices/connect` | `adb connect host:port` |
| `POST` | `/api/v1/devices/pair` | Wireless debugging pairing |
| `GET` | `/api/v1/devices/{serial}/info` | Hardware, battery, storage, network |
| `GET` | `/api/v1/devices/{serial}/capabilities` | What this phone supports |
| `POST` | `/api/v1/devices/{serial}/input/{tap,swipe,text,key}` | Inject input |
| `GET` | `/api/v1/devices/{serial}/screenshot` | PNG screenshot |
| `GET` | `/api/v1/devices/{serial}/notifications` | Current notifications |
| `GET` | `/api/v1/devices/{serial}/call` | Call state and caller number |
| `POST` | `/api/v1/devices/{serial}/call/{answer,end,mute,speaker,dial}` | Call control |
| `GET`/`POST` | `/api/v1/devices/{serial}/messages` | Threads / compose |
| `GET`/`POST`/`DELETE` | `/api/v1/devices/{serial}/files` | Browse, upload, delete |
| `GET` | `/api/v1/devices/{serial}/apps` | Installed apps |
| `WS` | `/api/v1/ws?token=…` | JSON events + binary JPEG frames |

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `adb: no devices found` | Enable USB debugging, accept the RSA prompt, try `palmlink doctor`. |
| Device shows `unauthorized` | Unlock the phone and accept the "Allow USB debugging" dialog. |
| Device shows `offline` | `adb kill-server && adb start-server`, or use *Refresh*. |
| Mirror is slow | Install `pillow` (raw capture path), or use the native scrcpy mode. |
| Calls do not answer | Some ROMs block `cmd telecom`; PalmLink falls back to key events. Check *Capabilities*. |
| Clipboard does nothing | Android restricts clipboard access for `shell` on many ROMs. |
| `401 Unauthorized` | Reload with the token URL from the terminal, or `palmlink token`. |
| `command not found: palmlink` | Activate the venv, or call `.venv/bin/palmlink` directly. |
| `externally-managed-environment` | Debian/Ubuntu blocks system pip — use the venv. |

Full list: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Security

PalmLink can control your phone, so it is treated as a privileged tool:

- Loopback-only by default; remote access requires an explicit flag **and** the token.
- Constant-time token comparison, rate limiting, strict CSP, `no-store` API responses.
- File access is sandboxed to `PALMLINK_FILE_ROOT`; path traversal is rejected.
- No shell endpoint, no arbitrary command execution, no telemetry.

See [SECURITY.md](SECURITY.md) for the threat model and how to report a vulnerability.

## Contributing

Contributions are welcome — bug reports, new device quirks, docs and code. Start with
[CONTRIBUTING.md](CONTRIBUTING.md), and please follow the
[Code of Conduct](CODE_OF_CONDUCT.md).

Good first issues live in the [issue tracker](https://github.com/Harishwaran18/Supreme-Palm-Tree/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).

## Roadmap

- Android companion app for headless SMS sending and richer call control
- Direct `scrcpy-server` streaming into the browser (hardware H.264, 30+ fps)
- Contact name resolution for calls and messages
- Multi-device mirror at once

Full list in [docs/ROADMAP.md](docs/ROADMAP.md).

## License

[MIT](LICENSE) © Harishwaran

PalmLink is an independent project. It is not affiliated with Microsoft, Google, ASUS or Samsung.
