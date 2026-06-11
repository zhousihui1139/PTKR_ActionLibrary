#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = WORKSPACE_ROOT / "config/action_library_sources_20260611.json"
OUTPUT_PREFIX = "output/production_full_usable_export_01/"
MEDIA_EXTS = {".gif", ".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov"}
FBX_KEYS = (
    "fbx",
    "human_fbx",
    "weapon_fbx",
    "shield_fbx",
    "accepted_weapon_fbx",
    "bow_fbx",
    "output_fbx",
)


def esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def safe_name(value: object, fallback: str = "item") -> str:
    text = str(value if value is not None else fallback)
    text = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in text).strip("_")
    return text[:180] or fallback


def sha1_text(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_source_path(path_value: object, pipeline_root: Path) -> Path | None:
    if not path_value:
        return None
    value = str(path_value)
    if value.startswith("http://") or value.startswith("https://"):
        return None
    if value.startswith(OUTPUT_PREFIX):
        return pipeline_root / value
    marker = "/output/production_full_usable_export_01/"
    if marker in value:
        tail = value.split(marker, 1)[1]
        return pipeline_root / "output/production_full_usable_export_01" / tail
    p = Path(value)
    if p.is_absolute():
        return p
    return pipeline_root / value


def rel_to_root(path: Path, root: Path) -> str:
    return os.path.relpath(path, root)


def link_or_copy(src: Path, dst: Path) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        return "exists"
    try:
        os.link(src, dst)
        return "hardlink"
    except OSError:
        shutil.copy2(src, dst)
        return "copy"


def classify_action(row: dict[str, Any], source_kind: str) -> tuple[str, str, list[str]]:
    project = str(row.get("project") or row.get("group_id") or "UNKNOWN")
    name = str(row.get("anim_asset_name") or row.get("name") or row.get("id") or "")
    hay = " ".join(
        str(row.get(key) or "")
        for key in ("kind", "render_mode", "group_id", "anim", "anim_asset_name", "mesh", "mesh_asset_name")
    ).lower()
    tags: list[str] = []
    if "mounted" in source_kind or "horse" in hay or "mount__" in hay:
        family = "mounted"
        subject = "horse" if "horse" in hay else "mounted"
        tags.append("mounted")
    elif "bow" in hay or "archer" in hay:
        family = "ranged"
        subject = "human"
        tags.append("bow")
    elif "spear" in hay or "shield" in hay:
        family = "melee_shield"
        subject = "human"
        if "spear" in hay:
            tags.append("spear")
        if "shield" in hay:
            tags.append("shield")
    elif "axe" in hay:
        family = "melee_dual"
        subject = "human"
        tags.append("axe")
    elif "sword" in hay:
        family = "melee_sword"
        subject = "human"
        tags.append("sword")
    else:
        family = "general"
        subject = "human"
    lowered_name = name.lower()
    for word in ("idle", "walk", "run", "jog", "attack", "hit", "guard", "death", "dodge", "jump", "equip", "stun", "throw", "trot", "gallop"):
        if word in lowered_name:
            tags.append(word)
    if project not in tags:
        tags.append(project)
    return family, subject, sorted(set(tags))


def action_id(source_key: str, row: dict[str, Any], index: int | None = None) -> str:
    raw = "|".join(
        str(row.get(key) or "")
        for key in (
            "__source_key",
            "project",
            "group_id",
            "id",
            "name",
            "anim",
            "anim_asset_name",
            "mesh",
            "fbx",
            "human_fbx",
            "weapon_fbx",
            "shield_fbx",
            "gif",
            "__src",
        )
    )
    if index is not None:
        raw = f"{index}|{raw}"
    return f"{safe_name(source_key)}__{sha1_text(raw)[:16]}"


def media_destination(formal_root: Path, row: dict[str, Any], source_key: str, src: Path, role: str) -> Path:
    project = safe_name(row.get("project") or row.get("group_id") or "UNKNOWN")
    action = safe_name(row.get("anim_asset_name") or row.get("id") or row.get("name") or src.stem)
    suffix = src.suffix.lower() or ".bin"
    return formal_root / "media" / role / safe_name(source_key) / project / f"{action}__{sha1_text(str(src))[:10]}{suffix}"


def fbx_destination(formal_root: Path, row: dict[str, Any], source_key: str, src: Path, role: str) -> Path:
    project = safe_name(row.get("project") or row.get("group_id") or "UNKNOWN")
    action = safe_name(row.get("anim_asset_name") or row.get("id") or row.get("name") or src.stem)
    return formal_root / "assets" / "fbx" / safe_name(source_key) / project / f"{action}__{safe_name(role)}__{sha1_text(str(src))[:10]}{src.suffix.lower() or '.fbx'}"


def load_full12_rows(config: dict[str, Any]) -> list[dict[str, Any]]:
    source = next(item for item in config["sources"] if item["source_key"] == "full12_live_10_project")
    script_path = Path(source["builder_script"])
    spec = importlib.util.spec_from_file_location("ptkr_full12_builder", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {script_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    legacy_rows, _, _ = mod.load_legacy_rows()
    fixed_rows, _, _ = mod.load_fixed_rows()
    archer_rows, _, _ = mod.load_rendered_manifest_rows(mod.ARCHER_MANIFESTS)
    missing_rows, _, _ = mod.load_missing5_rows()
    rows = legacy_rows + fixed_rows + archer_rows + missing_rows
    for row in rows:
        row["__source_key"] = source["source_key"]
        row["__source_kind"] = source["kind"]
        row["__source_url"] = source["source_url"]
        row["__source_root"] = source["source_root"]
        if "__src" in row:
            row["gif"] = str(Path(source["source_root"]) / row["__src"])
    return rows


def load_manifest_rows(source: dict[str, Any]) -> list[dict[str, Any]]:
    manifest = load_json(Path(source["manifest"]))
    rows = [dict(row) for row in manifest.get("results") or manifest.get("rows") or [] if row.get("status") == "rendered"]
    for row in rows:
        row["__source_key"] = source["source_key"]
        row["__source_kind"] = source["kind"]
        row["__source_url"] = source["source_url"]
        row["__source_root"] = source["source_root"]
    return rows


def collect_rows(config: dict[str, Any]) -> list[dict[str, Any]]:
    rows = load_full12_rows(config)
    for source in config["sources"]:
        if source["source_key"] == "full12_live_10_project":
            continue
        rows.extend(load_manifest_rows(source))
    return rows


def init_db(db: sqlite3.Connection) -> None:
    db.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS sources (
          source_key TEXT PRIMARY KEY,
          kind TEXT NOT NULL,
          source_url TEXT,
          source_root TEXT,
          notes TEXT,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS actions (
          action_id TEXT PRIMARY KEY,
          source_key TEXT NOT NULL,
          project TEXT NOT NULL,
          family TEXT NOT NULL,
          subject TEXT NOT NULL,
          anim_name TEXT,
          anim_path TEXT,
          skeleton TEXT,
          mesh TEXT,
          render_mode TEXT,
          route TEXT,
          frame_count INTEGER,
          fps REAL,
          sequence_length REAL,
          canvas_width_px INTEGER,
          canvas_height_px INTEGER,
          ground_anchor_screen_y INTEGER,
          tags_json TEXT NOT NULL,
          raw_json TEXT NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY(source_key) REFERENCES sources(source_key)
        );
        CREATE TABLE IF NOT EXISTS action_assets (
          asset_id TEXT PRIMARY KEY,
          action_id TEXT NOT NULL,
          role TEXT NOT NULL,
          asset_type TEXT NOT NULL,
          source_path TEXT NOT NULL,
          library_path TEXT NOT NULL,
          relative_url TEXT,
          bytes INTEGER,
          link_mode TEXT NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY(action_id) REFERENCES actions(action_id)
        );
        CREATE TABLE IF NOT EXISTS combo_presets (
          combo_id TEXT PRIMARY KEY,
          role TEXT NOT NULL,
          rider_action_id TEXT,
          mount_action_id TEXT,
          weapon_family TEXT,
          status TEXT NOT NULL,
          notes TEXT,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ai_action_requests (
          request_id TEXT PRIMARY KEY,
          prompt TEXT NOT NULL,
          target_family TEXT,
          target_subject TEXT,
          status TEXT NOT NULL,
          created_at TEXT NOT NULL,
          result_action_id TEXT
        );
        """
    )


def insert_source_rows(db: sqlite3.Connection, config: dict[str, Any], now: str) -> None:
    for source in config["sources"]:
        db.execute(
            """
            INSERT OR REPLACE INTO sources(source_key, kind, source_url, source_root, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                source["source_key"],
                source["kind"],
                source.get("source_url"),
                source.get("source_root"),
                source.get("notes"),
                now,
            ),
        )


def row_float(row: dict[str, Any], key: str) -> float | None:
    try:
        value = row.get(key)
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def row_int(row: dict[str, Any], key: str) -> int | None:
    try:
        value = row.get(key)
        return None if value in (None, "") else int(value)
    except (TypeError, ValueError):
        return None


def ingest_assets(
    db: sqlite3.Connection,
    formal_root: Path,
    pipeline_root: Path,
    row: dict[str, Any],
    aid: str,
    now: str,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    source_key = row["__source_key"]

    def add_asset(role: str, path_value: object, asset_type: str) -> None:
        src = resolve_source_path(path_value, pipeline_root)
        if src is None or not src.exists() or not src.is_file():
            return
        dst = (
            media_destination(formal_root, row, source_key, src, "gifs" if asset_type == "gif" else role)
            if asset_type in {"gif", "preview", "contact"}
            else fbx_destination(formal_root, row, source_key, src, role)
        )
        mode = link_or_copy(src, dst)
        rel = rel_to_root(dst, formal_root)
        asset_id = f"{aid}__{safe_name(role)}__{sha1_text(str(src))[:12]}"
        db.execute(
            """
            INSERT OR REPLACE INTO action_assets(
              asset_id, action_id, role, asset_type, source_path, library_path, relative_url, bytes, link_mode, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (asset_id, aid, role, asset_type, str(src), str(dst), rel, src.stat().st_size, mode, now),
        )
        records.append({"role": role, "asset_type": asset_type, "source": str(src), "relative_url": rel, "bytes": src.stat().st_size})

    add_asset("preview_gif", row.get("gif") or row.get("__src"), "gif")
    add_asset("contact_sheet", row.get("contact"), "contact")
    for key in FBX_KEYS:
        add_asset(key, row.get(key), "fbx")
    return records


def build_database(config: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    formal_root = Path(config["formal_project"]["root"])
    pipeline_root = Path(config["pipeline_root"])
    metadata_dir = formal_root / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    db_path = metadata_dir / "action_library.sqlite"
    if db_path.exists():
        db_path.unlink()
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    init_db(db)
    now = datetime.now().isoformat(timespec="seconds")
    insert_source_rows(db, config, now)
    action_assets: dict[str, list[dict[str, Any]]] = {}
    project_counts: Counter[str] = Counter()
    family_counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()
    for index, row in enumerate(rows, 1):
        aid = action_id(row["__source_key"], row, index)
        family, subject, tags = classify_action(row, row["__source_kind"])
        project = str(row.get("project") or row.get("group_id") or "UNKNOWN")
        frame_count = row_int(row, "frame_count")
        fps = row_float(row, "game_8_direction_sampling_fps")
        if fps is None:
            fps = row_float(row, "fps")
        canvas_width = row_int(row, "canvas_width_px") or config["formal_project"]["canvas_width_px"]
        canvas_height = row_int(row, "canvas_height_px") or config["formal_project"]["canvas_height_px"]
        ground_anchor = config["formal_project"]["ground_anchor_screen_y"]
        ground = row.get("ground_anchor")
        if isinstance(ground, dict):
            ground_anchor = int(ground.get("ground_screen_y_px") or ground_anchor)
        db.execute(
            """
            INSERT OR REPLACE INTO actions(
              action_id, source_key, project, family, subject, anim_name, anim_path, skeleton, mesh,
              render_mode, route, frame_count, fps, sequence_length, canvas_width_px, canvas_height_px,
              ground_anchor_screen_y, tags_json, raw_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                aid,
                row["__source_key"],
                project,
                family,
                subject,
                row.get("anim_asset_name") or row.get("name") or row.get("id"),
                row.get("anim"),
                row.get("anim_skeleton") or row.get("skeleton"),
                row.get("mesh") or row.get("skeletal_asset"),
                row.get("render_mode"),
                row.get("route"),
                frame_count,
                fps,
                row_float(row, "sequence_length"),
                canvas_width,
                canvas_height,
                ground_anchor,
                json.dumps(tags, ensure_ascii=False),
                json.dumps(row, ensure_ascii=False, sort_keys=True),
                now,
            ),
        )
        action_assets[aid] = ingest_assets(db, formal_root, pipeline_root, row, aid, now)
        project_counts[project] += 1
        family_counts[family] += 1
        source_counts[row["__source_key"]] += 1
    db.execute(
        """
        INSERT OR REPLACE INTO combo_presets(combo_id, role, rider_action_id, mount_action_id, weapon_family, status, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "preset_lancer_rider_plus_horse",
            "lancer",
            None,
            None,
            "spear",
            "template",
            "用于挑选人类长枪/盾动作 + 马动作后生成枪骑兵组合。",
            now,
        ),
    )
    db.execute(
        """
        INSERT OR REPLACE INTO combo_presets(combo_id, role, rider_action_id, mount_action_id, weapon_family, status, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "preset_horse_archer_rider_plus_horse",
            "horse_archer",
            None,
            None,
            "bow",
            "template",
            "用于挑选弓兵动作 + 马动作后生成弓骑兵组合。",
            now,
        ),
    )
    db.commit()
    db.close()
    return {
        "db_path": str(db_path),
        "rows": len(rows),
        "project_counts": dict(sorted(project_counts.items())),
        "family_counts": dict(sorted(family_counts.items())),
        "source_counts": dict(sorted(source_counts.items())),
        "asset_records": sum(len(v) for v in action_assets.values()),
    }


def query_actions(db_path: Path) -> list[dict[str, Any]]:
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    rows = db.execute(
        """
        SELECT a.*, (
          SELECT relative_url FROM action_assets aa
          WHERE aa.action_id = a.action_id AND aa.role = 'preview_gif'
          LIMIT 1
        ) AS preview_url,
        (
          SELECT COUNT(*) FROM action_assets aa
          WHERE aa.action_id = a.action_id AND aa.asset_type = 'fbx'
        ) AS fbx_count
        FROM actions a
        ORDER BY a.source_key, a.project, a.anim_name
        """
    ).fetchall()
    db.close()
    result: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["tags"] = json.loads(item.pop("tags_json") or "[]")
        item.pop("raw_json", None)
        result.append(item)
    return result


def build_html(config: dict[str, Any], summary: dict[str, Any], actions: list[dict[str, Any]]) -> str:
    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    projects = sorted({str(a["project"]) for a in actions})
    families = sorted({str(a["family"]) for a in actions})
    sources = sorted({str(a["source_key"]) for a in actions})
    total_fbx = sum(int(a.get("fbx_count") or 0) for a in actions)
    cards = []
    for action in actions:
        tags = " ".join(f"<span>{esc(tag)}</span>" for tag in action["tags"][:8])
        preview = action.get("preview_url") or ""
        card = f"""
<article class="action-card"
  data-project="{esc(action['project'])}"
  data-family="{esc(action['family'])}"
  data-subject="{esc(action['subject'])}"
  data-source="{esc(action['source_key'])}"
  data-tags="{esc(' '.join(action['tags']))}"
  data-name="{esc(action.get('anim_name') or '')}"
  data-action-id="{esc(action['action_id'])}">
  <button class="pick" type="button" title="加入组合草稿">+</button>
  <img src="{esc(preview)}" loading="lazy" alt="{esc(action.get('anim_name') or action['action_id'])}">
  <div class="meta">
    <strong>{esc(action.get('anim_name') or action['action_id'])}</strong>
    <small>{esc(action['project'])} · {esc(action['family'])} · FBX {esc(action.get('fbx_count') or 0)}</small>
    <div class="tags">{tags}</div>
  </div>
</article>"""
        cards.append(card)
    actions_json = json.dumps(
        [
            {
                "action_id": a["action_id"],
                "name": a.get("anim_name"),
                "project": a["project"],
                "family": a["family"],
                "subject": a["subject"],
                "source": a["source_key"],
                "preview": a.get("preview_url"),
                "fbx_count": a.get("fbx_count"),
                "tags": a["tags"],
            }
            for a in actions
        ],
        ensure_ascii=False,
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PTKR 动作库 · Formal 20260611</title>
<style>
:root{{color-scheme:light;--ink:#18202a;--muted:#647181;--line:#d9e0e7;--bg:#f7f8fb;--panel:#fff;--accent:#0f766e;--accent2:#9a3412}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
header{{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.96);border-bottom:1px solid var(--line);padding:14px 18px}}
h1{{margin:0 0 8px;font-size:22px;letter-spacing:0}}.summary{{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}}.chip{{border:1px solid var(--line);background:#fff;border-radius:6px;padding:5px 8px;font-size:12px;color:var(--muted)}}
.toolbar{{display:grid;grid-template-columns:minmax(180px,1fr) repeat(3,minmax(120px,180px));gap:8px}}input,select,button{{height:34px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink);padding:0 10px;font:inherit}}button{{cursor:pointer}}button.primary{{background:var(--accent);border-color:var(--accent);color:#fff}}
main{{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:14px;padding:14px 18px}}.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px;align-content:start}}.action-card{{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden;min-width:0}}.action-card[hidden]{{display:none}}
.action-card img{{display:block;width:100%;aspect-ratio:4/3;object-fit:contain;background:#edf1f5}}.meta{{padding:9px}}.meta strong{{display:block;font-size:13px;line-height:1.25;min-height:32px;overflow-wrap:anywhere}}.meta small{{display:block;color:var(--muted);font-size:12px;margin-top:4px}}.tags{{display:flex;flex-wrap:wrap;gap:4px;margin-top:7px}}.tags span{{font-size:11px;color:#385063;background:#edf5f3;border-radius:4px;padding:2px 5px}}
.pick{{position:absolute;right:8px;top:8px;width:30px;height:30px;border-radius:50%;padding:0;background:#fff;border-color:#a8b5c2;font-size:18px;line-height:1}}aside{{position:sticky;top:112px;align-self:start;background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px;max-height:calc(100vh - 128px);overflow:auto}}aside h2{{font-size:16px;margin:0 0 8px}}.slot{{border:1px dashed #afbac5;border-radius:6px;padding:8px;margin:8px 0;min-height:62px;background:#fafcff}}.slot strong{{display:block;font-size:12px;color:var(--muted)}}.slot span{{font-size:13px;overflow-wrap:anywhere}}.library-note{{font-size:12px;color:var(--muted);line-height:1.5}}.ai-box textarea{{width:100%;min-height:90px;border:1px solid var(--line);border-radius:6px;padding:8px;resize:vertical}}.count-line{{font-size:12px;color:var(--muted);margin-top:8px}}
@media (max-width:900px){{main{{grid-template-columns:1fr}}aside{{position:static;max-height:none}}.toolbar{{grid-template-columns:1fr 1fr}}}}
</style>
</head>
<body>
<header>
<h1>PTKR 动作库</h1>
<div class="summary">
  <span class="chip">动作 {len(actions)}</span>
  <span class="chip">FBX 资产 {total_fbx}</span>
  <span class="chip">项目 {len(projects)}</span>
  <span class="chip">SQLite metadata/action_library.sqlite</span>
  <span class="chip">updated {esc(generated)}</span>
</div>
<div class="toolbar">
  <input id="search" type="search" placeholder="搜索动作、项目、标签">
  <select id="family"><option value="">全部分类</option>{''.join(f'<option>{esc(x)}</option>' for x in families)}</select>
  <select id="project"><option value="">全部项目</option>{''.join(f'<option>{esc(x)}</option>' for x in projects)}</select>
  <select id="source"><option value="">全部来源</option>{''.join(f'<option>{esc(x)}</option>' for x in sources)}</select>
</div>
<div class="count-line" id="countLine"></div>
</header>
<main>
<section class="grid" id="grid">{''.join(cards)}</section>
<aside>
  <h2>组合草稿</h2>
  <p class="library-note">挑选人类动作和马动作，用于后续生成枪骑兵、弓骑兵等组合。这里保存选择意图，真正拼合仍应走 UE/动画系统真值流程。</p>
  <div class="slot" data-slot="rider"><strong>人类动作</strong><span>未选择</span></div>
  <div class="slot" data-slot="mount"><strong>马动作</strong><span>未选择</span></div>
  <select id="comboRole">
    <option value="lancer">枪骑兵</option>
    <option value="horse_archer">弓骑兵</option>
    <option value="scout">侦察骑兵</option>
    <option value="heavy_cavalry">重骑兵</option>
  </select>
  <button class="primary" id="saveCombo" type="button">保存组合草稿</button>
  <div class="slot"><strong>当前组合</strong><span id="comboText">未生成</span></div>
  <div class="ai-box">
    <h2>AI 自定义动作</h2>
    <textarea id="aiPrompt" placeholder="描述想要的动作，例如：持枪骑兵低姿态冲刺后刺击，马保持慢跑"></textarea>
    <button id="stagePrompt" type="button">记录生成需求</button>
  </div>
</aside>
</main>
<script>
const actions = {actions_json};
const cards = [...document.querySelectorAll('.action-card')];
const state = {{ rider:null, mount:null, prompts:[] }};
function norm(v){{return (v||'').toLowerCase();}}
function applyFilters(){{
  const q = norm(document.querySelector('#search').value);
  const family = document.querySelector('#family').value;
  const project = document.querySelector('#project').value;
  const source = document.querySelector('#source').value;
  let visible = 0;
  cards.forEach(card => {{
    const hay = norm([card.dataset.name, card.dataset.project, card.dataset.family, card.dataset.subject, card.dataset.source, card.dataset.tags].join(' '));
    const ok = (!q || hay.includes(q)) && (!family || card.dataset.family === family) && (!project || card.dataset.project === project) && (!source || card.dataset.source === source);
    card.hidden = !ok;
    if (ok) visible++;
  }});
  document.querySelector('#countLine').textContent = `显示 ${{visible}} / ${{cards.length}}`;
}}
document.querySelectorAll('#search,#family,#project,#source').forEach(el => el.addEventListener('input', applyFilters));
cards.forEach(card => card.querySelector('.pick').addEventListener('click', () => {{
  const item = actions.find(a => a.action_id === card.dataset.actionId);
  const slot = item.subject === 'horse' || item.family === 'mounted' ? 'mount' : 'rider';
  state[slot] = item;
  document.querySelector(`[data-slot="${{slot}}"] span`).textContent = `${{item.name}} · ${{item.project}}`;
}}));
document.querySelector('#saveCombo').addEventListener('click', () => {{
  const role = document.querySelector('#comboRole').value;
  const rider = state.rider ? state.rider.name : '未选择人类动作';
  const mount = state.mount ? state.mount.name : '未选择马动作';
  document.querySelector('#comboText').textContent = `${{role}}: ${{rider}} + ${{mount}}`;
}});
document.querySelector('#stagePrompt').addEventListener('click', () => {{
  const prompt = document.querySelector('#aiPrompt').value.trim();
  if (!prompt) return;
  state.prompts.push({{ prompt, created_at:new Date().toISOString(), status:'planned' }});
  document.querySelector('#aiPrompt').value = '';
  document.querySelector('#comboText').textContent = `AI 需求已记录在本页状态：${{prompt}}`;
}});
applyFilters();
</script>
</body>
</html>
"""


def write_docs(formal_root: Path, config: dict[str, Any], summary: dict[str, Any]) -> None:
    docs = formal_root / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    text = f"""# PTKR Action Library Workflow

Generated: {datetime.now().isoformat(timespec="seconds")}

## Formal Output

- Root: `{formal_root}`
- Page: `index.html`
- SQLite: `metadata/action_library.sqlite`
- GIF media: `media/gifs/**`
- FBX assets: `assets/fbx/**`

## Sources

1. `full12_live_10_project`
   - URL: {config["sources"][0]["source_url"]}
   - Role: accepted 10-project full_12fps infantry/action preview.
2. `mounted_spear_selected_315_inplace_dedup`
   - URL: {config["sources"][1]["source_url"]}
   - Role: selected mounted/horse action source for cavalry composition.

## Current Summary

```json
{json.dumps(summary, ensure_ascii=False, indent=2)}
```

## Rules

- Keep formal outputs self-contained with relative web paths.
- Preserve FBX and GIF as formal artifacts. Prefer hard links to avoid duplicating large files; copy only when linking fails.
- Store action metadata, source paths, formal paths, parameters, and combo templates in SQLite.
- Future rider + horse composition should use UE/runtime truth for transforms. The web page only records selection intent.
- AI generated custom actions should create `ai_action_requests` records first, then attach approved generated FBX/GIF as normal actions.
"""
    (docs / "WORKFLOW.md").write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the formal PTKR action library.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = parser.parse_args()
    config = load_json(Path(args.config))
    formal_root = Path(config["formal_project"]["root"])
    formal_root.mkdir(parents=True, exist_ok=True)
    (formal_root / "metadata").mkdir(exist_ok=True)
    rows = collect_rows(config)
    summary = build_database(config, rows)
    actions = query_actions(Path(summary["db_path"]))
    index = build_html(config, summary, actions)
    (formal_root / "index.html").write_text(index, encoding="utf-8")
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "formal_root": str(formal_root),
        "index": str(formal_root / "index.html"),
        **summary,
        "html_actions": len(actions),
        "preview_missing": sum(1 for action in actions if not action.get("preview_url")),
    }
    (formal_root / "metadata/build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_docs(formal_root, config, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
