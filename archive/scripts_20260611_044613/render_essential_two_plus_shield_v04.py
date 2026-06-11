#!/usr/bin/env python3
import argparse
import json
import math
import shutil
import sys
from datetime import datetime
from pathlib import Path

import bpy
from mathutils import Matrix


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
PIPELINE_MODULE_DIR = Path("/Volumes/MacSSD/data/ue_exports/PTKR_AssetExportTest/ue_asset_group_bake_pipeline/scripts")
if str(PIPELINE_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_MODULE_DIR))

import render_ue_direct_preview_mesh_view_v1 as view


PIPELINE_ROOT = Path("/Volumes/MacSSD/data/ue_exports/PTKR_AssetExportTest/ue_asset_group_bake_pipeline")
RUN_ROOT = PIPELINE_ROOT / "output/production_full_usable_export_01"
DEFAULT_SOURCE = RUN_ROOT / "ue_truth_attach_bake_01/blueprint_attachment_pose_batch_report.json"
DEFAULT_HUMAN_MESH_MANIFEST = RUN_ROOT / "true_weapon_review_01/ue_human_mesh_export_manifest.json"
DEFAULT_OUTPUT = RUN_ROOT / "true_weapon_review_01/real_mesh_composite_previews_view_v1_01"
VIEW_CONFIG = PIPELINE_ROOT / "config/ue_truth_preview_view.v1.json"


def load_human_mesh_rows(path):
    manifest = view.read_json(path, {})
    rows = {}
    for row in manifest.get("rows", []):
        fbx = row.get("fbx", "")
        if row.get("status") == "exported" and fbx and Path(fbx).exists():
            rows[row.get("name", "")] = row
    return rows


def parse_only_groups(text):
    return {item.strip() for item in str(text or "").split(",") if item.strip()}


def exported_targets(source, only_groups):
    rows = []
    for row in source.get("rows", source.get("targets", [])):
        required = [row.get("human_fbx"), row.get("weapon_fbx"), row.get("shield_fbx")]
        if not all(value and Path(value).exists() for value in required):
            continue
        if only_groups and row.get("group_id") not in only_groups:
            continue
        rows.append(row)
    return rows


def apply_coordinate_conversion(objects, degrees):
    if abs(degrees) < 0.0001:
        return "none"
    matrix = Matrix.Rotation(math.radians(degrees), 4, "X")
    for obj in objects:
        obj.matrix_world = matrix @ obj.matrix_world
    return f"weapon_fbx_import_space_x_rotation_degrees={degrees}; uniform coordinate-space conversion only, not framing or hand offset"


def row_weapon_x_rotation_degrees(target, args):
    value = target.get("weapon_x_rotation_degrees")
    if value is None or value == "":
        return float(args.weapon_x_rotation_degrees)
    return float(value)


def mesh_data_name(obj):
    data = getattr(obj, "data", None)
    return getattr(data, "name", "") if data else ""


def hide_old_weapon_shield_meshes(meshes):
    kept = []
    hidden = []
    for obj in meshes:
        data_name = mesh_data_name(obj).lower()
        obj_name = obj.name.lower()
        is_old_shield = data_name.startswith("cylinder") or ("shield" in obj_name and not data_name.startswith(("spear", "sm_sword", "sword")))
        if is_old_shield:
            obj.hide_viewport = True
            obj.hide_render = True
            hidden.append({"object": obj.name, "data": mesh_data_name(obj), "reason": "hide old shield mesh from accepted weapon_fbx to avoid double shield"})
        else:
            kept.append(obj)
    return kept, hidden


def prepare_target(target, human_rows, args):
    view.clear_scene()
    name = target.get("name", "")
    human_row = human_rows.get(name)
    if human_row:
        human_fbx = Path(human_row.get("fbx", ""))
    elif target.get("human_fbx") or target.get("human_mesh"):
        human_fbx = Path(target.get("human_fbx") or target.get("human_mesh"))
        human_row = {
            "name": name,
            "fbx": str(human_fbx),
            "source": "target_row_human_fbx",
        }
    else:
        raise RuntimeError(f"missing UE direct human mesh FBX export for target: {name}")
    weapon_fbx = Path(target.get("weapon_fbx") or target.get("fbx", ""))
    shield_fbx = Path(target.get("shield_fbx") or "")
    if not human_fbx.exists():
        raise RuntimeError(f"missing UE human mesh FBX: {human_fbx}")
    if not weapon_fbx.exists():
        raise RuntimeError(f"missing UE baked weapon FBX: {weapon_fbx}")
    if not shield_fbx.exists():
        raise RuntimeError(f"missing UE shield-only FBX: {shield_fbx}")

    human_objects, human_armature = view.import_fbx(human_fbx)
    weapon_objects, weapon_armature = view.import_fbx(weapon_fbx)
    shield_objects, shield_armature = view.import_fbx(shield_fbx)
    weapon_x_rotation_degrees = row_weapon_x_rotation_degrees(target, args)
    conversion_note = apply_coordinate_conversion(weapon_objects, weapon_x_rotation_degrees)
    shield_conversion_note = apply_coordinate_conversion(shield_objects, weapon_x_rotation_degrees)

    human_meshes, hidden_human = view.visible_meshes(human_objects)
    weapon_meshes_raw, hidden_weapon_collision = view.visible_meshes(weapon_objects)
    shield_meshes, hidden_shield_collision = view.visible_meshes(shield_objects)
    weapon_meshes, hidden_old_shield = hide_old_weapon_shield_meshes(weapon_meshes_raw)
    meshes = human_meshes + weapon_meshes + shield_meshes
    if not human_meshes:
        raise RuntimeError("UE human mesh FBX has no visible mesh")
    if not weapon_meshes:
        raise RuntimeError("UE baked weapon FBX has no visible spear/sword mesh after old shield filter")
    if not shield_meshes:
        raise RuntimeError("UE shield-only FBX has no visible shield mesh")
    view.apply_review_materials(meshes)

    animated = [obj for obj in [human_armature, weapon_armature, shield_armature, *human_objects, *weapon_objects, *shield_objects] if obj]
    start, end = view.frame_range(animated)
    bpy.context.scene.frame_start = start
    bpy.context.scene.frame_end = end
    return {
        "human_row": human_row,
        "human_fbx": human_fbx,
        "weapon_fbx": weapon_fbx,
        "shield_fbx": shield_fbx,
        "human_objects": human_objects,
        "weapon_objects": weapon_objects,
        "shield_objects": shield_objects,
        "meshes": meshes,
        "hidden_collision_mesh_names": hidden_human + hidden_weapon_collision + hidden_shield_collision,
        "hidden_old_shield_meshes": hidden_old_shield,
        "frame_start": start,
        "frame_end": end,
        "coordinate_space_conversion": conversion_note,
        "shield_coordinate_space_conversion": shield_conversion_note,
        "applied_weapon_x_rotation_degrees": weapon_x_rotation_degrees,
    }


def project_key(target):
    return target.get("project") or target.get("package") or target.get("group_id") or "ungrouped"


def target_id(target):
    return target.get("id") or target.get("name") or Path(target.get("fbx", "")).stem


def compute_project_scales(targets, human_rows, args, view_config):
    scales = {}
    grouped = {}
    for target in targets:
        prepared = prepare_target(target, human_rows, args)
        frames = view.selected_frames(prepared["frame_start"], prepared["frame_end"], args.max_render_frames)
        bounds = view.scene_bounds(prepared["meshes"], frames)
        axis = target.get("actor_forward_axis", args.actor_forward_axis)
        meta = view.camera_meta(bounds, axis, args, view_config)
        grouped.setdefault(project_key(target), []).append(meta["required_orthographic_scale"])
    for key, values in grouped.items():
        scales[key] = max(values)
    return scales


def compute_project_vertical_anchors(targets, human_rows, args, view_config):
    if args.vertical_anchor_mode != "project_ground":
        return {}
    world_up = view.axis_vector(view_config["camera"].get("world_up_axis", "+Z")).normalized()
    safe = view.safe_area_px(args, view_config)
    screen_y = float(args.ground_anchor_screen_y or round(args.height * 0.79))
    grouped = {}
    for target in targets:
        prepared = prepare_target(target, human_rows, args)
        frames = view.selected_frames(prepared["frame_start"], prepared["frame_end"], args.max_render_frames)
        bounds = view.scene_bounds(prepared["meshes"], frames)
        ground_coord = min(corner.dot(world_up) for corner in view.bounds_corners(bounds))
        grouped.setdefault(project_key(target), []).append(ground_coord)
    anchors = {}
    for key, values in grouped.items():
        anchors[key] = {
            "mode": "project_ground",
            "world_up": view.serialize_vector(world_up),
            "ground_coord": round(float(min(values)), 6),
            "ground_screen_y_px": round(screen_y, 3),
            "safe_area_px": safe,
            "policy": (
                "Use one project-level ground/foot baseline for vertical camera target; "
                "preserve UE evaluated subject and attachment transforms."
            ),
        }
    return anchors


def apply_vertical_anchor(meta, bounds, args, view_config, anchor):
    if not anchor:
        return meta, None
    world_up = meta["world_up"].normalized()
    scale = float(meta["orthographic_scale"])
    ground_coord = float(anchor["ground_coord"])
    ground_screen_y = float(anchor["ground_screen_y_px"])
    target_coord = ground_coord + (ground_screen_y - args.height * 0.5) * scale / args.height
    current_coord = meta["camera_target"].dot(world_up)
    target = meta["camera_target"] + world_up * (target_coord - current_coord)
    meta["camera_target"] = target
    meta["camera_position"] = target - meta["camera_forward"] * float(view_config["camera"].get("camera_distance_cm", 1000.0)) / 100.0
    corners = view.bounds_corners(bounds)
    projected = view.projected_bounds(corners, meta["screen_right"], world_up, target, scale, args.width, args.height)
    safe = view.safe_area_px(args, view_config)
    meta["projected_bounds_px"] = projected
    meta["safe_area_fit"] = (
        projected["min_x"] >= safe["min_x"]
        and projected["max_x"] <= safe["max_x"]
        and projected["min_y"] >= safe["min_y"]
        and projected["max_y"] <= safe["max_y"]
    )
    return meta, {
        "mode": anchor["mode"],
        "ground_coord": anchor["ground_coord"],
        "ground_screen_y_px": anchor["ground_screen_y_px"],
        "target_coord": round(float(target_coord), 6),
        "policy": anchor["policy"],
    }


def make_contact(copied_frames, contact_path):
    if not copied_frames:
        return ""
    contact_path.parent.mkdir(parents=True, exist_ok=True)
    view.run([view.MAGICK, *copied_frames, "+append", contact_path])
    return view.safe_rel(contact_path)


def render_target(target, human_rows, args, view_config, project_scale, project_vertical_anchor=None):
    prepared = prepare_target(target, human_rows, args)
    frames = view.selected_frames(prepared["frame_start"], prepared["frame_end"], args.max_render_frames)
    bounds = view.scene_bounds(prepared["meshes"], frames)
    scale = project_scale
    max_scale = float(view_config.get("framing", {}).get("maximum_scale_cm", 1200.0)) / 100.0
    attempts = []
    final_payload = None

    for attempt in range(1, args.max_safe_area_attempts + 1):
        axis = target.get("actor_forward_axis", args.actor_forward_axis)
        row_for_view = dict(target)
        row_for_view["actor_forward_axis"] = axis
        row_for_view["actor_forward_source"] = target.get(
            "actor_forward_source",
            "resource-level axis candidate; requires user confirmation from four-direction panel",
        )
        meta = view.camera_meta(bounds, axis, args, view_config, scale_override=scale)
        meta, vertical_anchor = apply_vertical_anchor(meta, bounds, args, view_config, project_vertical_anchor)
        view.setup_camera(meta, args, view_config)

        group = view.safe_name(target.get("group_id") or "ungrouped")
        name = view.safe_name(target_id(target))
        gif_path = args.output_root / "gifs" / group / f"{name}_true_mesh_composite_view_v1.gif"
        frames_dir = args.output_root / "frames_6" / group / name
        raw_frames, final_frames, copied_frames = view.render_frames(
            gif_path,
            frames_dir,
            prepared["frame_start"],
            prepared["frame_end"],
            args,
            view_config,
        )
        pixel_check = view.pixel_safe_area_check(raw_frames, args, view_config)
        view_meta = view.serialize_view(row_for_view, args, view_config, bounds, meta)
        attempts.append(
            {
                "attempt": attempt,
                "orthographic_scale": view_meta["orthographic_scale"],
                "safe_area_fit": view_meta["safe_area_fit"],
                "pixel_safe_area_fit": pixel_check["pixel_safe_area_fit"],
                "pixel_bounds_px": pixel_check.get("pixel_bounds_px"),
                "camera_target": view.serialize_vector(meta["camera_target"]),
                "vertical_anchor": vertical_anchor,
            }
        )
        final_payload = (gif_path, frames_dir, final_frames, copied_frames, pixel_check, view_meta)
        if view_meta["safe_area_fit"] and pixel_check["pixel_safe_area_fit"]:
            break
        factor = max(view.pixel_scale_factor(pixel_check, args), 1.08)
        next_scale = math.ceil(scale * factor * 1.08 * 100.0) / 100.0
        if next_scale <= scale:
            next_scale = scale + 0.1
        scale = next_scale
        if scale > max_scale:
            break

    gif_path, frames_dir, final_frames, copied_frames, pixel_check, view_meta = final_payload
    contact = make_contact(copied_frames, gif_path.with_name(gif_path.stem + "_contact.png"))
    result = dict(target)
    result.update(
        {
            "status": "rendered" if view_meta["safe_area_fit"] and pixel_check["pixel_safe_area_fit"] else "safe_area_failed",
            "gif": view.safe_rel(gif_path),
            "contact": contact,
            "frames_6": view.safe_rel(frames_dir),
            "frame_count": len(final_frames),
            "frame_start": prepared["frame_start"],
            "frame_end": prepared["frame_end"],
            "human_mesh": str(prepared["human_fbx"]),
            "human_mesh_export_row": prepared["human_row"],
            "human_action_fbx": target.get("human_fbx", ""),
            "ue_baked_weapon_fbx": str(prepared["weapon_fbx"]),
            "shield_fbx": str(prepared["shield_fbx"]),
            "visible_mesh_names": [mesh.name for mesh in prepared["meshes"]],
            "visible_mesh_data_names": [mesh_data_name(mesh) for mesh in prepared["meshes"]],
            "hidden_collision_mesh_names": prepared["hidden_collision_mesh_names"],
            "hidden_old_shield_meshes": prepared["hidden_old_shield_meshes"],
            "safe_area_attempts": attempts,
            "vertical_anchor": vertical_anchor,
            "coordinate_space_conversion": prepared["coordinate_space_conversion"],
            "shield_coordinate_space_conversion": prepared["shield_coordinate_space_conversion"],
            "applied_weapon_x_rotation_degrees": prepared["applied_weapon_x_rotation_degrees"],
            "route": (
                "accepted full_12fps human_fbx + accepted full_12fps spear/sword weapon_fbx "
                "+ v02 UE shield_l socket_then_relative Shield_Mesh-only FBX; old Cylinder shield from weapon_fbx hidden only to avoid double shield; "
                "camera/canvas/sampling/framing only; v03 honors per-row weapon_x_rotation_degrees from accepted source."
            ),
        }
    )
    result.update(view_meta)
    result.update(pixel_check)
    return result


def write_report(out_root, manifest):
    lines = [
        "# True Weapon Mesh Composite View V1",
        "",
        f"- Source UE truth report: `{manifest['source_manifest']}`",
        f"- UE human mesh manifest: `{manifest['ue_human_mesh_manifest']}`",
        f"- Output root: `{manifest['output_root']}`",
        f"- Rendered: {manifest['summary']['rendered']}",
        f"- Safe area failed: {manifest['summary']['safe_area_failed']}",
        f"- Errors: {manifest['summary']['errors']}",
        "",
        "## 结论",
        "",
        "- 主预览使用 UE 直导人体 AnimSequence preview mesh FBX。",
        "- 武器 mesh 使用 UE Blueprint/component/socket/evaluated-pose baked FBX，不按手骨重猜位置。",
        "- 只通过 camera/canvas/framing 统一视角和安全区；最终渲染像素 bbox 不通过时不标为正常主预览。",
        "",
    ]
    for result in manifest.get("results", []):
        lines.extend(
            [
                f"## {result.get('name')}",
                "",
                f"- Status: `{result.get('status')}`",
                f"- GIF: `{result.get('gif')}`",
                f"- Contact: `{result.get('contact')}`",
                f"- Frames: `{result.get('frames_6')}`",
                f"- Human mesh: `{result.get('human_mesh')}`",
                f"- UE baked weapon FBX: `{result.get('ue_baked_weapon_fbx')}`",
                f"- Pixel safe area fit: `{result.get('pixel_safe_area_fit')}`",
                f"- Pixel bounds: `{result.get('pixel_bounds_px')}`",
                f"- Coordinate conversion: `{result.get('coordinate_space_conversion')}`",
                "",
            ]
        )
    if manifest.get("errors"):
        lines.extend(["## Errors", ""])
        for error in manifest["errors"]:
            lines.append(f"- {error.get('name')}: {error.get('error')}")
    (out_root / "report.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--ue-human-mesh-manifest", type=Path, default=DEFAULT_HUMAN_MESH_MANIFEST)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--view-config", type=Path, default=VIEW_CONFIG)
    parser.add_argument("--only-groups", default="")
    parser.add_argument("--actor-forward-axis", default="+Y")
    parser.add_argument("--weapon-x-rotation-degrees", type=float, default=90.0)
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    parser.add_argument("--fps", type=int)
    parser.add_argument("--max-render-frames", type=int)
    parser.add_argument("--max-safe-area-attempts", type=int, default=5)
    parser.add_argument("--vertical-anchor-mode", choices=["bbox_center", "project_ground"], default="bbox_center")
    parser.add_argument("--ground-anchor-screen-y", type=float, default=0.0)
    parser.add_argument("--clean", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else None)

    if args.clean and args.output_root.exists():
        shutil.rmtree(args.output_root)
    args.output_root.mkdir(parents=True, exist_ok=True)
    source = view.read_json(args.source, {})
    view_config = view.read_json(args.view_config, {})
    args.width = args.width or int(view_config.get("canvas", {}).get("width_px", 1024))
    args.height = args.height or int(view_config.get("canvas", {}).get("height_px", 768))
    args.fps = args.fps or int(view_config.get("sampling", {}).get("gif_fps", 12))
    args.max_render_frames = args.max_render_frames or int(view_config.get("sampling", {}).get("gif_max_frames", 24))
    human_rows = load_human_mesh_rows(args.ue_human_mesh_manifest)
    targets = exported_targets(source, parse_only_groups(args.only_groups))

    results = []
    errors = []
    scales = {}
    vertical_anchors = {}
    try:
        scales = compute_project_scales(targets, human_rows, args, view_config)
    except Exception as exc:
        errors.append({"phase": "compute_project_scales", "error": str(exc)})
    try:
        vertical_anchors = compute_project_vertical_anchors(targets, human_rows, args, view_config)
    except Exception as exc:
        errors.append({"phase": "compute_project_vertical_anchors", "error": str(exc)})

    for target in targets:
        try:
            scale = scales.get(project_key(target))
            if not scale:
                prepared = prepare_target(target, human_rows, args)
                frames = view.selected_frames(prepared["frame_start"], prepared["frame_end"], args.max_render_frames)
                bounds = view.scene_bounds(prepared["meshes"], frames)
                scale = view.camera_meta(bounds, target.get("actor_forward_axis", args.actor_forward_axis), args, view_config)[
                    "required_orthographic_scale"
                ]
            results.append(render_target(target, human_rows, args, view_config, scale, vertical_anchors.get(project_key(target))))
        except Exception as exc:
            errors.append({"name": target.get("name"), "group_id": target.get("group_id"), "error": str(exc)})

    manifest = {
        "schema_version": 1,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source_manifest": str(args.source),
        "ue_human_mesh_manifest": str(args.ue_human_mesh_manifest),
        "output_root": view.safe_rel(args.output_root),
        "route": "Essential two-pack v03 renderer: accepted human+spear/sword baseline plus UE shield-only socket_then_relative rebake; per-row weapon_x_rotation_degrees is honored.",
        "render_requirement": {"width": args.width, "height": args.height, "ground_anchor_screen_y": args.ground_anchor_screen_y, "actor_forward_axis": args.actor_forward_axis},
        "preview_view_config": str(args.view_config),
        "subject_transform_policy": view_config.get("hard_rules", {}).get("subject_transform_policy"),
        "canvas_width_px": args.width,
        "canvas_height_px": args.height,
        "project_orthographic_scales": scales,
        "project_vertical_anchors": vertical_anchors,
        "summary": {
            "targets": len(targets),
            "rendered": sum(1 for row in results if row.get("status") == "rendered"),
            "safe_area_failed": sum(1 for row in results if row.get("status") != "rendered"),
            "errors": len(errors),
        },
        "results": results,
        "errors": errors,
    }
    (args.output_root / "preview_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_report(args.output_root, manifest)
    print(json.dumps(manifest["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
