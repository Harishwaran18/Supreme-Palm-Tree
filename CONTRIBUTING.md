# Contributing to PalmLink

Thanks for taking the time to contribute. PalmLink talks to real hardware, so small, well-tested
changes are much easier to review than large rewrites.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest              # 100+ tests, no phone required
ruff check src tests
ruff format --check src tests
```

The test suite uses a fake `adb` binary (`tests/fake_adb.py`), so everything except real-hardware
behaviour can be verified without a device.

## Ways to help

- **Report a device quirk.** Many `dumpsys` formats differ between OEMs. Include your phone model,
  Android version and the raw command output.
- **Improve docs.** Setup steps, screenshots, troubleshooting entries.
- **Add a capability probe** when a feature works on one ROM but not another.
- **Fix bugs.** Link the issue, add a regression test, keep the diff focused.

## Ground rules

- Be respectful. The [Code of Conduct](CODE_OF_CONDUCT.md) applies to every interaction.
- One logical change per pull request.
- New behaviour needs a test. Bug fixes need a test that fails without the fix.
- Keep the public API additive. Breaking changes need a discussion issue first.
- Never commit tokens, device serials, real phone numbers or personal data. Use the fixtures in
  `tests/`.

## Project layout

```
src/palmlink/
  adb.py             ADB client + output parsers
  config.py          settings and token storage
  events.py          in-process pub/sub
  models.py          request payloads
  api/               FastAPI app, routes, WebSocket, security middleware
  services/          one module per phone capability
  web/               static UI (no build step)
tests/               pytest suite + fake adb
docs/                setup, architecture, roadmap
```

## Adding a capability

1. Add a parser plus a service function in `src/palmlink/services/<area>.py`.
2. Add the probe to `services/capabilities.py` so the UI can explain when it is unavailable.
3. Expose it in `api/routes_*.py` with a Pydantic payload.
4. Add tests for the parser, the service and the endpoint.
5. Update the feature table in `README.md`.

## Commit messages

Use the imperative mood and a short subject line:

```
Add call mute fallback for Android 11
Fix notification parser on One UI 6
Document wireless ADB pairing
```

## Review process

- CI must be green (lint, format, tests on Python 3.10–3.13).
- At least one maintainer review.
- Squash merge is preferred; the PR title becomes the commit subject.

## Security issues

Do **not** open a public issue for a vulnerability. Follow [SECURITY.md](SECURITY.md).

## License

By contributing you agree that your work is licensed under the [MIT License](LICENSE).
