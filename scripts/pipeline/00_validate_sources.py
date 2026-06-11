#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import DEFAULT_CONFIG, load_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate configured PTKR action-library sources.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = parser.parse_args()
    config = load_config(args.config)
    checks = []
    for source in config["sources"]:
        item = {"source_key": source["source_key"], "kind": source["kind"], "errors": []}
        for key in ("source_root", "manifest", "builder_script"):
            if key in source and source[key] and not Path(source[key]).exists():
                item["errors"].append(f"missing {key}: {source[key]}")
        checks.append(item)
    ok = all(not item["errors"] for item in checks)
    print(json.dumps({"ok": ok, "checks": checks}, ensure_ascii=False, indent=2))
    raise SystemExit(0 if ok else 2)


if __name__ == "__main__":
    main()
