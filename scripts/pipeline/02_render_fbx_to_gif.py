#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import DEFAULT_CONFIG


def main() -> None:
    parser = argparse.ArgumentParser(description="Official wrapper for FBX -> GIF render profiles.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--profile", required=True, help="Profile name in config/render_profiles.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    profile_path = Path(args.config).with_name("render_profiles.json")
    if not profile_path.exists():
        raise SystemExit(f"Missing render profile file: {profile_path}")
    profiles = json.loads(profile_path.read_text(encoding="utf-8"))
    profile = profiles.get(args.profile)
    if not profile:
        raise SystemExit(f"Unknown render profile: {args.profile}")
    script = Path(profile["script"])
    command = [sys.executable, str(script)]
    command.extend(str(arg) for arg in profile.get("args", []))
    print(json.dumps({"profile": args.profile, "command": command, "dry_run": args.dry_run}, ensure_ascii=False, indent=2))
    if not args.dry_run:
        raise SystemExit(subprocess.call(command))


if __name__ == "__main__":
    main()
