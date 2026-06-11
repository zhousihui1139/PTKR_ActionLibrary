#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO_ROOT / "config/action_library_sources_20260611.json"


def run(step: str, *args: str) -> None:
    script = REPO_ROOT / "scripts/pipeline" / step
    command = [sys.executable, str(script), *args]
    print("+", " ".join(command), flush=True)
    rc = subprocess.call(command)
    if rc:
        raise SystemExit(rc)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the PTKR action-library pipeline.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--url", default="http://127.0.0.1:8769/PTKR_ActionLibrary/library/index.html")
    args = parser.parse_args()
    run("00_validate_sources.py", "--config", args.config)
    run("03_build_action_library.py", "--config", args.config)
    run("05_http_verify_library.py", "--url", args.url)


if __name__ == "__main__":
    main()
