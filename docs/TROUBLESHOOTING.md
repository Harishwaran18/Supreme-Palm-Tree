# Troubleshooting

Every error below is one users actually hit. Start with the fastest path:

```bash
./scripts/setup.sh          # Linux, macOS, WSL, Git Bash
.\scripts\setup.ps1         # Windows PowerShell
```

If that fails, find your message in the tables below.

## Install and environment errors

| Error you see | What it means | Fix |
| --- | --- | --- |
| `zsh: no matches found: .[jpeg]` | zsh tries to glob the brackets | Quote it: `pip install -e ".[jpeg]"` |
| `bash: pip: command not found` | pip is not on PATH | `python3 -m pip install -e ".[jpeg]"` |
| `error: externally-managed-environment` | Debian 12 / Ubuntu 23+ blocks system-wide pip (PEP 668) | Use a venv: `python3 -m venv .venv && source .venv/bin/activate` then install again |
| `error: Microsoft Visual C++ 14.0 required` (Windows) | a dependency tried to compile | Update pip first: `python -m pip install -U pip`; wheels then install without a compiler |
| `python3-venv is not installed` | Debian/Ubuntu venv module missing | `sudo apt install python3-venv` |
| `No module named venv` | Python built without venv | Install the full `python3` package, or use `virtualenv` |
| `ERROR: Package 'palmlink' requires a different Python: 3.9.x` | Python too old | Install Python 3.10+ and recreate `.venv` |
| `ssl.SSLCertVerificationError` during pip | corporate proxy / antivirus TLS interception | `pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org ...` or fix the CA bundle |

## "Command not found" after install

| Error you see | Fix |
| --- | --- |
| `palmlink: command not found` | The venv is not active. Run `.venv/bin/palmlink ...` (Linux/macOS) or `.\.venv\Scripts\palmlink.exe ...` (Windows), or activate it: `source .venv/bin/activate` / `.\.venv\Scripts\Activate.ps1` |
| `source: command not found` (Windows) | `source` is bash-only. In PowerShell: `.\.venv\Scripts\Activate.ps1`. If scripts are blocked: `Set-ExecutionPolicy -Scope Process RemoteSigned` |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | Same as above: allow scripts for the current session only |
| `ModuleNotFoundError: No module named 'palmlink'` | You ran `python -m palmlink` with a different interpreter. Use `.venv/bin/python -m palmlink` or the `palmlink` entry point |
| `ModuleNotFoundError: No module named 'multipart'` | Old install without `python-multipart`. Reinstall: `pip install -e ".[jpeg]"` |

## adb and device errors

| Error you see | Fix |
| --- | --- |
| `adb: command not found` | Install platform-tools: `sudo apt install adb`, `brew install --cask android-platform-tools`, `winget install Google.PlatformTools`. Reopen the terminal so PATH updates |
| `adb server version doesn't match this client` | Two adb versions running. `adb kill-server`, then start only one (close Android Studio / vendor tools) |
| `no devices/emulators found` | Cable is charge-only, USB debugging is off, or the RSA prompt was not accepted. Run `adb devices`, unlock the phone, tap **Allow** |
| `device unauthorized` | `adb kill-server && adb start-server`, then accept the prompt. Still stuck: Developer options → **Revoke USB debugging authorizations** and replug |
| `device offline` | Replug the cable, or `adb reconnect`. Avoid USB hubs and virtual-machine passthrough |
| `more than one device/emulator` | Pick the device in the PalmLink sidebar (every call is serial-scoped), or unplug the extra one |
| `failed to authenticate to <ip>:5555` | Wireless debugging pairing expired. Use **Connect over Wi-Fi** in the UI again and enter the fresh pairing code |
| `error: closed` / `protocol fault` | Stale adb server: `adb kill-server && adb start-server` |
| Works in terminal, not in PalmLink | `PALMLINK_ADB=/full/path/to/adb palmlink serve` (GUI apps often have a shorter PATH) |

## Phone-side behaviour

| Symptom | Fix |
| --- | --- |
| Taps do nothing on Xiaomi/Redmi/POCO | Enable **USB debugging (Security settings)** in Developer options, then reboot the adb server |
| Taps do nothing on Realme/Oppo/OnePlus | Enable **Disable permission monitoring** in Developer options |
| Mirror is black | The screen is off or locked. Press the power key button in the UI, or wake the phone |
| Mirror is 2-3 fps | Install `pillow` (`pip install pillow`) for the JPEG path, or use native scrcpy mode |
| Answer/End does nothing | The ROM blocks `cmd telecom`. PalmLink falls back to key events; check the Capabilities panel. Some ROMs need the phone unlocked |
| SMS list is empty | The ROM restricts `content://sms` for the shell user. Check Capabilities → SMS history |
| Clipboard does nothing | Android restricts clipboard access to the focused app; many ROMs deny it for `shell` |
| No call audio on the laptop | Expected. Android does not route call audio over ADB — pair the phone as a Bluetooth headset (see README) |
| Notifications arrive late | They are polled every `PALMLINK_POLL_INTERVAL` seconds (default 2.5). Lower it for faster updates |

## Server errors

| Symptom | Fix |
| --- | --- |
| `[Errno 98] address already in use` | Another instance is running: `palmlink serve --port 8766`, or stop the old one |
| `401 Unauthorized` in the browser | Open the tokenised URL printed at startup, or run `palmlink token` and append `?token=...` |
| `403 Forbidden` on a file path | The file browser is sandboxed to `/sdcard`. Paths outside it are rejected by design |
| `Refusing to bind to a non-loopback address` | That is the safety default. Use `--allow-remote` only on a trusted network |
| Browser shows a blank page | Hard refresh (`Ctrl+Shift+R`) — the CSP forbids cached inline script from older versions |
| `palmlink doctor` says adb MISSING but `adb devices` works | Doctor honours `PALMLINK_ADB`. Point it at the binary: `PALMLINK_ADB=$(which adb) palmlink doctor` |

## Still stuck?

Collect this and open an issue:

```bash
palmlink doctor
python -V
python -m pip show palmlink | head -3
adb version
```

Attach the output to a bug report — it answers most of the questions in one shot.
