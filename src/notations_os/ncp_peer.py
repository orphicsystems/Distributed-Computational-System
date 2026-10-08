"""Adapter to NCP's existing retained host; synthetic statistics only."""

import argparse
from pathlib import Path
import sys
from ciw.agent_mcp import from_profile, serve
from .peer import parse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", type=Path, required=True)
    args = parser.parse_args()
    path = args.profile.resolve(strict=True)
    # NCP retains content-addressed filenames under attempt directories.
    # Preserve full request identity without exceeding Win32 legacy path limits.
    if sys.platform == "win32" and not str(path).startswith("\\\\?\\"):
        path = Path("\\\\?\\" + str(path))
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Profile exceeds bounds")
    profile = parse(raw)
    if profile["allow_operations"] != ["statistics.v1"] or not profile["output_dir"]:
        raise ValueError("This OS adapter binds only retained builtin statistics")
    output = path.parent / profile["output_dir"]
    host = from_profile(path, instrument="builtin", resume=output.exists())
    try:
        return serve(host, sys.stdin.buffer, sys.stdout.buffer)
    finally:
        host.close()


if __name__ == "__main__":
    raise SystemExit(main())
