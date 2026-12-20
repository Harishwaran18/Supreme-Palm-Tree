# Security Policy

PalmLink controls a phone, so a security bug here can mean someone else reads your messages or
places calls. Please report problems privately and give us time to ship a fix.

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | ✅ |

## Reporting a vulnerability

- Email **harishwaran@users.noreply.github.com** with the details.
- Or use GitHub's [private vulnerability reporting](https://github.com/Harishwaran18/Supreme-Palm-Tree/security/advisories/new).
- Do not open a public issue.

Please include the version (`palmlink --version`), operating system, phone model and Android
version, and a minimal reproduction. We aim to acknowledge within 72 hours and to publish a fix or
mitigation within 30 days for confirmed issues.

## Threat model

**What PalmLink protects against**

- Other users on the same machine reading the API token: the token file is created with mode
  `0600`, and tokens are never written to logs.
- Random local processes or web pages calling the API: every route except `/api/v1/health`
  requires a bearer token, and the UI ships a strict Content Security Policy with no third-party
  scripts.
- Requests from the network by default: the server binds `127.0.0.1` and rejects non-loopback
  clients unless the operator passes `--allow-remote`.
- Escape from the file browser sandbox: every path is normalised and must stay inside
  `PALMLINK_FILE_ROOT`.
- Brute force from a runaway client: a per-client request cap returns `429`.
- Token comparison timing leaks: `hmac.compare_digest` is used everywhere.

**What PalmLink does not protect against**

- A local attacker who can already run code as your user. They can read the token file and call
  `adb` directly; ADB itself is the real trust boundary.
- A compromised phone. If the phone is rooted or malicious, it can lie about everything it reports.
- Anyone you intentionally expose the server to. `--allow-remote` is a deliberate trade-off: use a
  VPN, an SSH tunnel or a reverse proxy with TLS instead of opening a port to the internet.
- Shoulder surfing. The mirror shows whatever is on the phone screen.

## Hardening checklist

- Keep the default loopback binding. For remote access prefer
  `ssh -L 8765:127.0.0.1:8765 you@host` over `--allow-remote`.
- Rotate the token if you ever paste it somewhere: delete `~/.config/palmlink/token` and restart.
- Run `adb kill-server` when you are done; a running ADB server accepts connections from any local
  process.
- Revoke USB debugging authorisation on the phone if you used a shared computer.
- Keep the phone's "Wireless debugging" off when you are not pairing.

## Secure development

- No `shell=True` subprocesses. Arguments are passed as lists and validated.
- No arbitrary command endpoint. Inputs are constrained by Pydantic models and allowlists.
- Phone numbers, package names and paths are validated before reaching `adb`.
- The UI escapes every value it renders; notification and SMS bodies are treated as untrusted.

## Disclosure

We credit reporters in the release notes unless you ask to stay anonymous.
