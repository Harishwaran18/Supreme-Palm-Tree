# AGENTS.md

Repository memory for coding agents working on PalmLink.

## What this is

A local Python server (FastAPI) plus a dependency-free static frontend that controls an Android
phone through `adb`. Package lives in `src/palmlink/`, tests in `tests/`, docs in `docs/`.

## Commands

```bash
pip install -e ".[dev,jpeg]"   # or: make dev
python -m pytest               # full suite, no phone needed (uses tests/fake_adb.py)
ruff check src tests && ruff format --check src tests
python -m palmlink serve --open
make demo                      # server against the fake device, token demo-token-123456
python -m build && twine check dist/*   # package sanity
```

## Conventions

- Python 3.10+ syntax, `from __future__ import annotations` at the top of every module.
- Services are pure functions over an `AdbClient`: `service(adb, serial, ...) -> dict | dataclass`.
  They raise `PalmLinkError` subclasses from `errors.py`; the API maps them to status codes.
- Parsers (`parse_*`) are separate from I/O so they can be unit tested against captured output.
- Routes stay thin: validate with Pydantic models in `models.py`, call a service, return a dict.
- Frontend is plain HTML/CSS/JS with no build step. Escape every dynamic value; CSP forbids
  inline script and third-party origins.
- Never add a shell endpoint or pass client strings into `shell=True`.

## Testing notes

- `tests/fake_adb.py` simulates `adb devices/shell/exec-out/pull/push` and telecom. Set
  `FAKE_ADB_LOG=<path>` to record every invocation; tests assert on the logged command.
- The simulated screen is drawn in `raw_frame()` and cached under the system temp directory,
  keyed by a hash of that function's source, because every capture is a fresh process.
- `FAKE_TELECOM_FAIL=1` simulates ROMs without `cmd telecom`; `FAKE_CALL_DUMP=<dumpsys output>`
  fakes the telephony registry.
- The `adb` fixture builds a real `AdbClient` pointed at the fake binary — do not mock it.
- `settings` fixture points the config dir at `tmp_path` and clears `PALMLINK_TOKEN`.

## Gotchas

- `python-multipart` is required for the file-upload route; it is a runtime dependency.
- Pillow is optional at runtime (JPEG fast path) but required by `test_screen.py`.
- The token file is mode `0600`; `PALMLINK_TOKEN` overrides it without touching disk.
- The server refuses non-loopback clients unless `--allow-remote` (or `PALMLINK_ALLOW_REMOTE`).
- Static assets are served with `Cache-Control: no-cache`; a cached script from before an upgrade
  is the usual reason the browser shows old behaviour after a change.
- `docs/screenshot.png` is captured from the running app against the fake device (`make demo`).
