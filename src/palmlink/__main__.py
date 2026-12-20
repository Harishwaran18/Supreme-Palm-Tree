"""Command line entry point: ``palmlink serve``, ``palmlink doctor``, ``palmlink token``."""

from __future__ import annotations

import argparse
import sys
import webbrowser
from urllib.parse import quote

from . import __version__
from .config import TOKEN_FILENAME, Settings, config_dir, load_or_create_token

BANNER = r"""
  ____       _ _     _     _
 |  _ \ __ _| | |   | |   (_)_ __
 | |_) / _` | | |   | |   | | '_ \
 |  __/ (_| | | |___| |___| | | | |
 |_|   \__,_|_|_____|_____|_|_| |_|
"""


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    from .api.app import create_app

    settings = Settings.from_env()
    if args.host:
        settings.host = args.host
    if args.port:
        settings.port = args.port
    if args.allow_remote:
        settings.allow_remote = True

    if not settings.is_loopback and not settings.allow_remote:
        print(
            "Refusing to listen on a non-loopback address without --allow-remote.\n"
            "Anyone who reaches the port and has the token can control your phone.",
            file=sys.stderr,
        )
        return 2

    host = "127.0.0.1" if settings.host in {"0.0.0.0", "::"} else settings.host
    url = f"http://{host}:{settings.port}/?token={quote(settings.token)}"

    print(BANNER)
    print(f"  PalmLink {__version__}")
    print(f"  Open this URL in your browser:\n\n    {url}\n")
    print(f"  API token file: {config_dir() / TOKEN_FILENAME}")
    if settings.allow_remote:
        print("  Remote access is ENABLED. Keep the token private.")
    print()

    if args.open:
        webbrowser.open(url)

    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level=args.log_level,
    )
    return 0


def _doctor(_args: argparse.Namespace) -> int:
    from .adb import AdbClient
    from .config import Settings
    from .services.capabilities import probe
    from .services.screen import ScrcpyManager

    ok = True
    settings = Settings.from_env()
    adb = AdbClient(settings.adb_binary)
    print(f"PalmLink {__version__}\n")

    if adb.available():
        print(f"  adb          found  ({adb.version()})")
    else:
        ok = False
        print("  adb          MISSING — install Android platform-tools")

    scrcpy = ScrcpyManager(settings.scrcpy_binary, settings.adb_binary)
    print(f"  scrcpy       {'found' if scrcpy.available() else 'not installed (optional)'}")

    try:
        import PIL  # noqa: F401

        print("  pillow       found  (fast JPEG mirroring)")
    except ImportError:
        print("  pillow       missing (mirroring falls back to PNG; pip install pillow)")

    if adb.available():
        devices = adb.devices()
        print(f"\n  devices      {len(devices)} connected")
        for device in devices:
            print(f"    - {device.serial}  [{device.state}]  {device.label}")
        ready = [device for device in devices if device.ready]
        if ready:
            caps = probe(adb, ready[0].serial, scrcpy.binary)
            print("\n  capabilities")
            for name, value in caps.as_dict().items():
                if name == "notes":
                    continue
                print(f"    {name:<15} {'yes' if value else 'no'}")
            for note in caps.notes:
                print(f"    note: {note}")
        else:
            print("\n  No authorised device. Enable USB debugging and accept the prompt.")
    print("\n" + ("All good." if ok else "Fix the items marked MISSING above."))
    return 0 if ok else 1


def _token(_args: argparse.Namespace) -> int:
    print(load_or_create_token())
    print(f"# stored in {config_dir() / TOKEN_FILENAME}", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="palmlink",
        description="Control an Android phone from your laptop over ADB.",
    )
    parser.add_argument("--version", action="version", version=f"palmlink {__version__}")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="start the local web app (default)")
    serve.add_argument("--host", help="bind address (default 127.0.0.1)")
    serve.add_argument("--port", type=int, help="bind port (default 8765)")
    serve.add_argument(
        "--allow-remote",
        action="store_true",
        help="allow non-loopback clients; required when binding a LAN address",
    )
    serve.add_argument("--open", action="store_true", help="open the UI in a browser")
    serve.add_argument(
        "--log-level",
        default="info",
        choices=["critical", "error", "warning", "info", "debug"],
    )
    serve.set_defaults(func=_serve)

    doctor = sub.add_parser("doctor", help="check adb, scrcpy and device readiness")
    doctor.set_defaults(func=_doctor)

    token = sub.add_parser("token", help="print the API token")
    token.set_defaults(func=_token)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        args = parser.parse_args(["serve"])
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
