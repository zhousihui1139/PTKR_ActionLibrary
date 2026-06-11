#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import DEFAULT_CONFIG, load_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Official wrapper for UE -> FBX export profiles.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--profile", required=True, help="Profile name in config/ue_export_profiles.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    config = load_config(args.config)
    profile_path = Path(args.config).with_name("ue_export_profiles.json")
    if not profile_path.exists():
        raise SystemExit(f"Missing UE export profile file: {profile_path}")
    profiles = json.loads(profile_path.read_text(encoding="utf-8"))
    profile = profiles.get(args.profile)
    if not profile:
        raise SystemExit(f"Unknown UE export profile: {args.profile}")
    ue_cmd = profile.get("unreal_editor_cmd") or profiles.get("_defaults", {}).get("unreal_editor_cmd")
    uproject = profile.get("uproject") or profiles.get("_defaults", {}).get("uproject")
    ue_script = profile["ue_python_script"]
    command = [ue_cmd, uproject, "-run=pythonscript", f"-script={ue_script}"]
    for arg in profile.get("args", []):
        command.append(str(arg).format(**config))
    report = {"profile": args.profile, "command": command, "dry_run": args.dry_run}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not args.dry_run:
        raise SystemExit(subprocess.call(command))


if __name__ == "__main__":
    main()
