# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Interface redesigned around a neutral surface palette with one accent colour: flat panels,
  hairline borders, tabular numerals for live values, icon controls in the key bar, underlined
  panel tabs, visible focus rings and reduced-motion support. The simulated device now renders a
  full home screen, and the README screenshot was recaptured from the running app.
- Static assets are served with `Cache-Control: no-cache` so an upgrade never leaves a stale
  script in the browser.
- README restructured for evaluation: table of contents, explicit project status and verification
  scope, per-area feature tables with status vocabulary, performance notes, device compatibility
  matrix and a stated security model.

### Planned

- Android companion app for headless SMS sending and richer call control
- Direct `scrcpy-server` H.264 streaming into the browser
- Contact name resolution for calls and messages
- Multi-device mirror

## [0.1.0] - 2026-12-20

First public release.

### Added

- Local web app (FastAPI + dependency-free frontend) served on `127.0.0.1` with a bearer token.
- Device discovery over USB and Wi-Fi, including wireless debugging pairing.
- Browser mirror: raw `screencap` → JPEG over WebSocket, tap/swipe/scroll/keys/text back to the
  phone, live fps and resolution badge.
- Native mirror mode that launches `scrcpy` with optional audio and recording.
- Notification mirroring with open-in-app and notification shade control.
- Call detection with caller number, plus answer, end, mute, speaker and dial with layered
  fallbacks for ROMs without `cmd telecom`.
- SMS threads and a composer that pre-fills the phone's messaging app.
- File browser with upload, download, mkdir and delete, sandboxed to a configurable root.
- App list, launch, force-stop, uninstall and APK install.
- Clipboard read/write where the ROM allows it.
- Per-device capability probing with human readable notes.
- Security middleware: token auth, constant-time comparison, rate limiting, CSP, `no-store`,
  loopback-only enforcement.
- CLI: `palmlink serve`, `palmlink doctor`, `palmlink token`.
- 100+ tests against a fake `adb` binary, covering parsers, services and every HTTP route.
- OSS scaffolding: MIT license, contributing guide, code of conduct, security policy, issue and PR
  templates, CI workflow, Dependabot.

[Unreleased]: https://github.com/Harishwaran18/Supreme-Palm-Tree/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Harishwaran18/Supreme-Palm-Tree/releases/tag/v0.1.0
