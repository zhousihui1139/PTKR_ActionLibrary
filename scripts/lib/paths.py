from __future__ import annotations

import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "config/action_library_sources_20260611.json"


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def repo_root() -> Path:
    return REPO_ROOT


def library_root(config: dict[str, Any]) -> Path:
    return Path(config["formal_project"]["root"])


def pipeline_root(config: dict[str, Any]) -> Path:
    return Path(config["pipeline_root"])
