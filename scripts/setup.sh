#!/usr/bin/env bash
# One-shot installer for PalmLink on Linux, macOS, WSL and Git Bash.
# Usage: ./scripts/setup.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ -t 1 ]; then
  C_INFO=$'\033[1;36m'; C_WARN=$'\033[1;33m'; C_ERR=$'\033[1;31m'; C_OFF=$'\033[0m'
else
  C_INFO=""; C_WARN=""; C_ERR=""; C_OFF=""
fi
info() { printf '%s==>%s %s\n' "$C_INFO" "$C_OFF" "$1"; }
warn() { printf '%swarning:%s %s\n' "$C_WARN" "$C_OFF" "$1"; }
die() { printf '%serror:%s %s\n' "$C_ERR" "$C_OFF" "$1" >&2; exit 1; }

info "checking Python"
PY=""
for candidate in python3.13 python3.12 python3.11 python3.10 python3 python; do
  command -v "$candidate" >/dev/null 2>&1 || continue
  if "$candidate" -c 'import sys; raise SystemExit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done
[ -n "$PY" ] || die "Python 3.10 or newer not found. Install it from https://www.python.org/downloads/ and run this again."
info "$("$PY" --version) at $(command -v "$PY")"

info "creating virtual environment in .venv"
if [ ! -d .venv ]; then
  "$PY" -m venv .venv || die "could not create .venv — on Debian/Ubuntu run: sudo apt install python3-venv"
fi

if [ -x .venv/bin/python ]; then
  VPY=.venv/bin/python
  ACTIVATE="source .venv/bin/activate"
  BIN=.venv/bin
elif [ -x .venv/Scripts/python.exe ]; then
  VPY=.venv/Scripts/python.exe
  ACTIVATE="source .venv/Scripts/activate"
  BIN=.venv/Scripts
else
  die ".venv exists but has no interpreter. Delete the .venv folder and run this script again."
fi

info "installing PalmLink (this pulls FastAPI, uvicorn, pydantic, pillow)"
"$VPY" -m pip install --quiet --upgrade pip
"$VPY" -m pip install --quiet -e ".[jpeg]" || die "pip install failed — see docs/TROUBLESHOOTING.md"

info "checking adb"
if command -v adb >/dev/null 2>&1; then
  info "adb found: $(adb version 2>/dev/null | head -1)"
else
  warn "adb is not on PATH. Install Android platform-tools, then rerun this script:"
  case "$(uname -s)" in
    Darwin) printf '    brew install --cask android-platform-tools\n' ;;
    Linux)  printf '    sudo apt install adb            # Debian/Ubuntu\n'
            printf '    sudo dnf install android-tools  # Fedora\n' ;;
    *)      printf '    Download platform-tools from https://developer.android.com/tools/releases/platform-tools and add it to PATH\n' ;;
  esac
fi

if ! command -v scrcpy >/dev/null 2>&1; then
  warn "scrcpy is not installed — the browser mirror still works at 2-10 fps."
fi

printf '\n%sPalmLink is installed.%s\n\n' "$C_INFO" "$C_OFF"
cat <<EOF
Next steps:

  $BIN/palmlink doctor          # verify adb and list your phone
  $BIN/palmlink serve --open    # start the app and open the UI

Or activate the environment once per terminal:

  $ACTIVATE
  palmlink serve --open

Enable USB debugging on the phone first: docs/SETUP-ANDROID.md
Stuck on an error? docs/TROUBLESHOOTING.md
EOF
