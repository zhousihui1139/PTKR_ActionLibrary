#!/usr/bin/env python3
from __future__ import annotations

import html
import json
import math
import os
from datetime import datetime
from pathlib import Path


PIPELINE_ROOT = Path("/Volumes/MacSSD/data/ue_exports/PTKR_AssetExportTest/ue_asset_group_bake_pipeline")
BASE_DIR = (
    PIPELINE_ROOT
    / "output/production_full_usable_export_01/experimental_preview_archive_01/full_12fps_10_project_append_20260610_01"
)
FIXED_ROOT = BASE_DIR / "three_project_fixed_full_render_20260611_01"
MISSING5_ROOT = BASE_DIR / "missing5_non_archer_full_render_20260611_01"
OUTPUT_PREFIX = "output/production_full_usable_export_01/"
REPLACED_PROJECTS = {
    "SpearShield_AnimSet",
    "EssentialSpearShieldAnimations",
    "EssentialSwordShieldAnimationPack",
}
LEGACY_MANIFESTS = [
    "render_12fps_uniform_cap_24/shard_01/preview_manifest.json",
    "render_12fps_uniform_cap_24/shard_02/preview_manifest.json",
    "render_12fps_uniform_cap_24/shard_03/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_01/shard_01/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_01/shard_02/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_01/shard_03/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_01/shard_04/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_02/shard_01/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_02/shard_02/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_02/shard_03/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_02/shard_04/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_03/shard_01/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_03/shard_02/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_03/shard_03/preview_manifest.json",
    "render_12fps_uniform_cap_24_gif_resume_03/shard_04/preview_manifest.json",
]
FIXED_SHARD_SOURCES = [
    FIXED_ROOT / "work/render_shards" / f"shard_{index:02d}_source.json"
    for index in range(1, 5)
]
FIXED_SHARD_MANIFESTS = [
    FIXED_ROOT / "render_12fps_uniform_cap_24_fixed" / f"shard_{index:02d}" / "preview_manifest.json"
    for index in range(1, 5)
]
MISSING5_SHARD_SOURCES = [
    MISSING5_ROOT / "work/render_shards" / f"shard_{index:02d}_source.json"
    for index in range(1, 5)
]
MISSING5_SHARD_MANIFESTS = [
    MISSING5_ROOT / "render_12fps_uniform_cap_24_missing5" / f"shard_{index:02d}" / "preview_manifest.json"
    for index in range(1, 5)
]
ARCHER_MANIFESTS = [
    "render_12fps_uniform_cap_24/archer_animsetpro_full_ikhandl_preview_01/preview_manifest.json",
]
MIN_PREVIEW_FRAMES = 5


def esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def safe_name(text: object) -> str:
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in str(text)).strip("_")


def result_id(row: dict) -> str:
    return str(row.get("id") or row.get("name") or row.get("sample") or row.get("fbx") or "")


def project_key(row: dict) -> str:
    return str(row.get("project") or row.get("group_id") or "UNKNOWN")


def frame_count(row: dict) -> int:
    try:
        return int(row.get("frame_count") or 0)
    except (TypeError, ValueError):
        return 0


def estimated_frame_count(row: dict) -> int:
    count = frame_count(row)
    if count > 0:
        return count
    try:
        length = float(row.get("sequence_length") or 0.0)
    except (TypeError, ValueError):
        length = 0.0
    return max(1, math.ceil(length * 12.0)) if length > 0 else 0


def is_short_preview(row: dict) -> bool:
    count = estimated_frame_count(row)
    return 0 < count < MIN_PREVIEW_FRAMES


def rel_asset(path_value: object) -> str:
    if not path_value:
        return ""
    value = str(path_value)
    if value.startswith(OUTPUT_PREFIX):
        value = value[len(OUTPUT_PREFIX) :]
    marker = "/output/production_full_usable_export_01/"
    if marker in value:
        value = value.split(marker, 1)[1]
    full_path = PIPELINE_ROOT / "output/production_full_usable_export_01" / value
    if full_path.exists():
        return os.path.relpath(full_path, BASE_DIR)
    if value.startswith("experimental_preview_archive_01/"):
        candidate = PIPELINE_ROOT / "output/production_full_usable_export_01" / value
        if candidate.exists():
            return os.path.relpath(candidate, BASE_DIR)
    return value


def asset_exists(rel_path: str) -> bool:
    return bool(rel_path) and (BASE_DIR / rel_path).exists()


def preview_path(row: dict) -> str:
    return str(row.get("gif") or row.get("preview") or row.get("webp") or row.get("mp4") or "")


def expected_fixed_rel(row: dict, shard_index: int) -> str:
    return expected_rel(FIXED_ROOT / "render_12fps_uniform_cap_24_fixed", row, shard_index)


def expected_rel(render_root: Path, row: dict, shard_index: int) -> str:
    group = safe_name(project_key(row))
    name = safe_name(result_id(row))
    if row.get("render_mode") == "human_plus_weapon":
        suffix = "human_weapon"
    else:
        suffix = "direct_mesh"
    path = (
        render_root
        / f"shard_{shard_index:02d}"
        / "gifs"
        / group
        / f"{name}_{suffix}_anchor_view_v1.gif"
    )
    return os.path.relpath(path, BASE_DIR)


def load_legacy_rows() -> tuple[list[dict], list[dict], list[dict]]:
    rows: list[dict] = []
    manifests: list[dict] = []
    short_rows: list[dict] = []
    for rel in LEGACY_MANIFESTS:
        path = BASE_DIR / rel
        if not path.exists():
            manifests.append({"path": rel, "exists": False, "rows": 0, "rendered": 0, "planned": 0, "short_rows": 0})
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        source_rows = data.get("results") or []
        rendered = 0
        short_count = 0
        for row in source_rows:
            if row.get("project") in REPLACED_PROJECTS:
                continue
            if row.get("status") != "rendered":
                continue
            if is_short_preview(row):
                short_rows.append(row)
                short_count += 1
                continue
            new_row = dict(row)
            new_row["__manifest"] = rel
            new_row["__src"] = rel_asset(preview_path(row))
            new_row["__asset_exists"] = asset_exists(new_row["__src"])
            new_row["__live_state"] = "rendered" if new_row["__asset_exists"] else "missing"
            rows.append(new_row)
            rendered += 1
        manifests.append(
            {"path": rel, "exists": True, "rows": len(source_rows), "rendered": rendered, "planned": 0, "short_rows": short_count}
        )
    return rows, manifests, short_rows


def load_rendered_manifest_rows(manifest_rels: list[str]) -> tuple[list[dict], list[dict], list[dict]]:
    rows: list[dict] = []
    manifests: list[dict] = []
    short_rows: list[dict] = []
    for rel in manifest_rels:
        path = BASE_DIR / rel
        if not path.exists():
            manifests.append({"path": rel, "exists": False, "rows": 0, "rendered": 0, "planned": 0, "short_rows": 0})
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        source_rows = data.get("results") or data.get("rows") or []
        rendered = 0
        short_count = 0
        for row in source_rows:
            if row.get("status") != "rendered":
                continue
            if is_short_preview(row):
                short_rows.append(row)
                short_count += 1
                continue
            new_row = dict(row)
            if project_key(new_row) == "bow__ArcherAnimsetPro":
                new_row["project"] = "ArcherAnimsetPro"
            new_row["__manifest"] = rel
            new_row["__src"] = rel_asset(preview_path(row))
            new_row["__asset_exists"] = asset_exists(new_row["__src"])
            new_row["__live_state"] = "rendered" if new_row["__asset_exists"] else "missing"
            rows.append(new_row)
            rendered += 1
        manifests.append(
            {"path": rel, "exists": True, "rows": len(source_rows), "rendered": rendered, "planned": 0, "short_rows": short_count}
        )
    return rows, manifests, short_rows


def load_fixed_actual_rows() -> dict[str, dict]:
    actual: dict[str, dict] = {}
    for manifest in FIXED_SHARD_MANIFESTS:
        if not manifest.exists():
            continue
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for row in data.get("results") or []:
            if row.get("status") == "rendered":
                actual[result_id(row)] = row
    return actual


def load_fixed_rows() -> tuple[list[dict], list[dict], list[dict]]:
    rows: list[dict] = []
    manifests: list[dict] = []
    short_rows: list[dict] = []
    actual = load_fixed_actual_rows()
    for index, source_path in enumerate(FIXED_SHARD_SOURCES, 1):
        rel_manifest = os.path.relpath(
            FIXED_ROOT / "render_12fps_uniform_cap_24_fixed" / f"shard_{index:02d}" / "preview_manifest.json",
            BASE_DIR,
        )
        if not source_path.exists():
            manifests.append({"path": rel_manifest, "exists": False, "rows": 0, "rendered": 0, "planned": 0, "short_rows": 0})
            continue
        source = json.loads(source_path.read_text(encoding="utf-8"))
        source_rows = source.get("rows") or []
        rendered = 0
        planned = 0
        short_count = 0
        for source_row in source_rows:
            if is_short_preview(source_row):
                sr = dict(source_row)
                sr["skip_reason"] = "estimated preview frame_count < 5"
                short_rows.append(sr)
                short_count += 1
                continue
            key = result_id(source_row)
            row = dict(actual.get(key) or source_row)
            row["__manifest"] = rel_manifest
            if key in actual:
                row["__src"] = rel_asset(preview_path(row))
                row["__live_state"] = "rendered" if asset_exists(row["__src"]) else "missing"
                rendered += 1
            else:
                row["__src"] = expected_fixed_rel(source_row, index)
                if asset_exists(row["__src"]):
                    row["__live_state"] = "rendered"
                    row["status"] = "rendered"
                    rendered += 1
                else:
                    row["__live_state"] = "planned"
                    row["status"] = "planned"
                    planned += 1
            row["__asset_exists"] = asset_exists(row["__src"])
            rows.append(row)
        manifests.append(
            {
                "path": rel_manifest,
                "exists": (BASE_DIR / rel_manifest).exists(),
                "rows": len(source_rows),
                "rendered": rendered,
                "planned": planned,
                "short_rows": short_count,
            }
        )
    return rows, manifests, short_rows


def load_missing5_actual_rows() -> dict[str, dict]:
    actual: dict[str, dict] = {}
    for manifest in MISSING5_SHARD_MANIFESTS:
        if not manifest.exists():
            continue
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for row in data.get("results") or []:
            if row.get("status") == "rendered":
                actual[result_id(row)] = row
    return actual


def load_missing5_rows() -> tuple[list[dict], list[dict], list[dict]]:
    rows: list[dict] = []
    manifests: list[dict] = []
    short_rows: list[dict] = []
    actual = load_missing5_actual_rows()
    render_root = MISSING5_ROOT / "render_12fps_uniform_cap_24_missing5"
    for index, source_path in enumerate(MISSING5_SHARD_SOURCES, 1):
        rel_manifest = os.path.relpath(render_root / f"shard_{index:02d}" / "preview_manifest.json", BASE_DIR)
        if not source_path.exists():
            manifests.append({"path": rel_manifest, "exists": False, "rows": 0, "rendered": 0, "planned": 0, "short_rows": 0})
            continue
        source = json.loads(source_path.read_text(encoding="utf-8"))
        source_rows = source.get("rows") or []
        rendered = 0
        planned = 0
        short_count = 0
        for source_row in source_rows:
            if is_short_preview(source_row):
                sr = dict(source_row)
                sr["skip_reason"] = "estimated preview frame_count < 5"
                short_rows.append(sr)
                short_count += 1
                continue
            key = result_id(source_row)
            row = dict(actual.get(key) or source_row)
            row["__manifest"] = rel_manifest
            if key in actual:
                row["__src"] = rel_asset(preview_path(row))
                row["__live_state"] = "rendered" if asset_exists(row["__src"]) else "missing"
                rendered += 1
            else:
                row["__src"] = expected_rel(render_root, source_row, index)
                if asset_exists(row["__src"]):
                    row["__live_state"] = "rendered"
                    row["status"] = "rendered"
                    rendered += 1
                else:
                    row["__live_state"] = "planned"
                    row["status"] = "planned"
                    planned += 1
            row["__asset_exists"] = asset_exists(row["__src"])
            rows.append(row)
        manifests.append(
            {
                "path": rel_manifest,
                "exists": (BASE_DIR / rel_manifest).exists(),
                "rows": len(source_rows),
                "rendered": rendered,
                "planned": planned,
                "short_rows": short_count,
            }
        )
    return rows, manifests, short_rows


def card(row: dict) -> str:
    src = row["__src"]
    name = row.get("anim_asset_name") or row.get("name") or row.get("id") or "preview"
    state = row.get("__live_state") or row.get("status") or "planned"
    badges = [
        esc(state),
        f"{esc(frame_count(row) or estimated_frame_count(row) or '')} frames",
        esc(row.get("render_mode") or ""),
        "media ok" if row["__asset_exists"] else "waiting media",
    ]
    if row.get("fixed_mount_route"):
        badges.insert(0, "fixed shield")
    classes = f"card {esc(state)}"
    media = f'<img loading="lazy" decoding="async" alt="{esc(name)}" src="{esc(src)}">'
    return f"""
<article class="{classes}">
  <a href="{esc(src)}" target="_blank" rel="noreferrer">{media}</a>
  <div class="body">
    <h3>{esc(name)}</h3>
    <p class="mono">{esc(result_id(row))}</p>
    <p class="mono">{esc(row.get("__manifest"))}</p>
    <div class="chips">{''.join(f'<span class="chip">{badge}</span>' for badge in badges)}</div>
  </div>
</article>"""


def project_notice(project: str) -> str:
    if project == "EssentialSpearShieldAnimations":
        return "本项目已切到 full shield-only UE runtime socket_then_relative rebake；页面先建卡片，GIF 生成后刷新即显示。"
    if project == "EssentialSwordShieldAnimationPack":
        return "本项目已切到 accepted sword weapon + full shield-only rebake；weapon_x_rotation_degrees=0，避免剑撑小。"
    if project == "SpearShield_AnimSet":
        return "本项目使用 full_12fps 既有 single_fbx 全量重渲染；短于 5 帧的条目沿用跳过规则。"
    if project == "ArcherAnimsetPro":
        return "本项目复用 full_12fps 既有 archer_animsetpro_full_ikhandl_preview_01 rendered GIF。"
    if project in {"Brutal_Double_Axe_Set", "HeavySword", "Sword_and_shield", "TwinSword_Animset_Expansion", "Two_Sword_AnimSet"}:
        return "本项目属于 full_12fps 10 项目补齐批次；页面先建卡片，GIF 生成后刷新即显示。"
    return ""


def build_html(rows: list[dict], manifests: list[dict], short_rows: list[dict]) -> str:
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(project_key(row), []).append(row)
    img_count = len(rows)
    rendered_count = sum(1 for row in rows if row.get("__live_state") == "rendered")
    planned_count = sum(1 for row in rows if row.get("__live_state") == "planned")
    missing_count = sum(1 for row in rows if not row["__asset_exists"])
    manifest_json = esc(json.dumps(manifests, ensure_ascii=False))
    sections = []
    for project in sorted(groups):
        items = sorted(groups[project], key=lambda row: result_id(row))
        notice = project_notice(project)
        notice_html = f'<p class="notice">{esc(notice)}</p>' if notice else ""
        project_rendered = sum(1 for row in items if row.get("__live_state") == "rendered")
        project_planned = sum(1 for row in items if row.get("__live_state") == "planned")
        project_waiting = sum(1 for row in items if not row["__asset_exists"])
        sections.append(
            f"""<details class="project" id="{esc(project)}" open>
  <summary class="project-summary">
    <span class="project-name">{esc(project)}</span>
    <span class="project-counts">{len(items)} cards · rendered {project_rendered} · planned {project_planned} · waiting {project_waiting}</span>
  </summary>
  {notice_html}
  <div class="grid">{''.join(card(row) for row in items)}</div>
</details>"""
        )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PTKR GIF Render Live Preview</title>
<style>
:root{{color-scheme:light;--bg:#e8e2d6;--panel:#faf7ef;--ink:#20231f;--muted:#646861;--line:#cfc5b4;--accent:#386f7d;--warn:#9b3d2e;--warn-bg:#fff0e8}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
header{{position:sticky;top:0;z-index:5;background:rgba(250,247,239,.97);border-bottom:1px solid var(--line);padding:12px 16px}}
h1{{margin:0 0 8px;font-size:20px;letter-spacing:0}}
.bar,.chips{{display:flex;flex-wrap:wrap;gap:8px;align-items:center}}
.chip{{border:1px solid var(--line);background:#eee8dc;border-radius:4px;padding:3px 7px;color:#29312d}}
.toggle-controls button{{border:1px solid var(--line);background:#f7f1e6;color:var(--ink);border-radius:5px;padding:4px 8px;font:inherit;cursor:pointer}}
.toggle-controls button:hover{{border-color:var(--accent);color:var(--accent)}}
main{{max-width:1680px;margin:0 auto;padding:16px}}
details.project{{margin:0 0 16px;border:1px solid var(--line);border-radius:8px;background:rgba(250,247,239,.5);padding:0 12px 12px}}
details.project:not([open]){{padding-bottom:0}}
.project-summary{{display:flex;gap:10px;align-items:baseline;justify-content:space-between;cursor:pointer;padding:10px 0;font-size:17px;font-weight:700}}
.project-summary::marker{{color:var(--accent)}}
.project-name{{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.project-counts{{font-size:13px;font-weight:500;color:var(--muted);white-space:nowrap}}
.notice{{margin:0 0 10px;padding:8px 10px;border:1px solid #d8ad96;background:var(--warn-bg);color:#5d2f22;border-radius:6px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden}}
.card.planned{{opacity:.72;border-style:dashed}}
.card.missing{{border-color:#c07a5e;background:#fff8f2}}
.card img{{width:100%;aspect-ratio:4/3;object-fit:contain;display:block;background:#f0eee7;border-bottom:1px solid var(--line)}}
.body{{padding:9px}}
h3{{margin:0 0 4px;font-size:14px;line-height:1.25}}
.mono{{font-family:Menlo,Consolas,monospace;font-size:11px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin:0 0 7px}}
header details{{margin-top:8px;color:var(--muted)}}
@media (max-width:720px){{
  .project-summary{{align-items:flex-start;flex-direction:column;gap:3px}}
  .project-counts{{white-space:normal}}
}}
</style>
</head>
<body>
<header>
<h1>PTKR GIF Render Live Preview</h1>
<div class="bar">
<span class="chip">cards {len(rows)}</span>
<span class="chip">rendered {rendered_count}</span>
<span class="chip">planned {planned_count}</span>
<span class="chip">img {img_count}</span>
<span class="chip">waiting media {missing_count}</span>
<span class="chip">跳过&lt;5帧 {len(short_rows)}</span>
<span class="chip">updated {esc(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))}</span>
<span class="toggle-controls"><button type="button" data-project-toggle="open">全部展开</button></span>
<span class="toggle-controls"><button type="button" data-project-toggle="close">全部收起</button></span>
</div>
<details><summary>manifest shards</summary><pre>{manifest_json}</pre></details>
</header>
<main>{''.join(sections)}</main>
<script>
document.querySelectorAll('[data-project-toggle]').forEach((button) => {{
  button.addEventListener('click', () => {{
    const shouldOpen = button.dataset.projectToggle === 'open';
    document.querySelectorAll('details.project').forEach((section) => {{
      section.open = shouldOpen;
    }});
  }});
}});
</script>
</body>
</html>
"""


def main() -> None:
    legacy_rows, legacy_manifests, legacy_short = load_legacy_rows()
    fixed_rows, fixed_manifests, fixed_short = load_fixed_rows()
    archer_rows, archer_manifests, archer_short = load_rendered_manifest_rows(ARCHER_MANIFESTS)
    missing5_rows, missing5_manifests, missing5_short = load_missing5_rows()
    rows = legacy_rows + fixed_rows + archer_rows + missing5_rows
    manifests = legacy_manifests + fixed_manifests + archer_manifests + missing5_manifests
    short_rows = legacy_short + fixed_short + archer_short + missing5_short
    live_index = BASE_DIR / "live_index.html"
    backup = BASE_DIR / f"live_index.before_10_project_completion_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
    if live_index.exists():
        backup.write_text(live_index.read_text(encoding="utf-8"), encoding="utf-8")
    live_index.write_text(build_html(rows, manifests, short_rows), encoding="utf-8")
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "live_index": str(live_index),
        "backup": str(backup),
        "rows": len(rows),
        "rendered": sum(1 for row in rows if row.get("__live_state") == "rendered"),
        "planned": sum(1 for row in rows if row.get("__live_state") == "planned"),
        "missing_media": sum(1 for row in rows if not row["__asset_exists"]),
        "short_preview_rows": len(short_rows),
        "replaced_projects": sorted(REPLACED_PROJECTS),
        "fixed_root": str(FIXED_ROOT),
        "missing5_root": str(MISSING5_ROOT),
        "archer_manifests": ARCHER_MANIFESTS,
        "manifests": manifests,
    }
    (BASE_DIR / "static_live_index_build_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
