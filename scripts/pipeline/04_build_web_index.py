#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import DEFAULT_CONFIG, repo_root


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild the action-library web page from SQLite by running the library builder.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = parser.parse_args()
    script = repo_root() / "scripts/support/build_ptkr_action_library.py"
    raise SystemExit(subprocess.call([sys.executable, str(script), "--config", args.config]))


if __name__ == "__main__":
    main()
