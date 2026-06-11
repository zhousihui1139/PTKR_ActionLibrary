#!/usr/bin/env python3
from pathlib import Path
import sys

import bpy


WORK_20260608 = Path("/Users/shuizhou/Documents/Codex/2026-06-08/ptkr-conflicting-probe-resolution/work")
if str(WORK_20260608) not in sys.path:
    sys.path.insert(0, str(WORK_20260608))

import render_anchor_preview_sample as anchor


_original_selected_frames = anchor.base.selected_frames
_original_gif_delay_plan = anchor.base.gif_delay_plan_cs_for_row
_original_gif_delay = anchor.base.gif_delay_cs_for_row
_original_prepare_scene = anchor.base.prepare_scene
_original_render_row = anchor.render_row


def _cap_for_row(row):
    override = row.get("preview_sampling_override")
    if isinstance(override, dict) and override.get("mode") == "uniform_cap":
        return max(1, int(override.get("max_frames") or 30))
    return 0


def _duration(row, original_frame_count, args):
    sequence_length = anchor.base.source_sequence_length(row)
    if sequence_length > 0:
        return sequence_length
    return max(1.0 / float(args.game_fps), original_frame_count / float(args.game_fps))


def _effective_frame_end(start, end, row):
    try:
        source_frame_count = int(row.get("source_frame_count") or row.get("ue_source_frame_count") or row.get("frame_count") or 0)
    except (TypeError, ValueError):
        source_frame_count = 0
    if source_frame_count <= 0:
        row.pop("_ue_source_frame_range_meta", None)
        return end
    # UE LevelSequence FBX imports can expose a terminal frame where skeletal animation
    # has reset while static component transform tracks remain at the last keyed pose.
    # Sampling that importer tail frame makes root-motion clips look like weapon drift.
    effective_end = min(int(end), int(start) + max(0, source_frame_count - 2))
    if effective_end < int(end):
        row["_ue_source_frame_range_meta"] = {
            "mode": "ue_source_frame_count_clamp",
            "import_frame_start": int(start),
            "import_frame_end": int(end),
            "source_frame_count": source_frame_count,
            "dropped_terminal_import_frame": True,
            "effective_frame_end": effective_end,
            "policy": "sample only UE-exported animation keys before the Blender FBX terminal reset frame",
        }
    else:
        row.pop("_ue_source_frame_range_meta", None)
    return effective_end


def _selected_frames(start, end, args, row=None):
    row = row or {}
    cap = _cap_for_row(row)
    effective_end = _effective_frame_end(start, end, row)
    frames = _original_selected_frames(start, effective_end, args, row)
    if not cap or len(frames) <= cap:
        row.pop("_uniform_cap_meta", None)
        return frames
    capped = anchor.view.selected_frames(start, effective_end, cap)
    row["_uniform_cap_meta"] = {
        "mode": "uniform_cap",
        "max_frames": cap,
        "original_frame_count": len(frames),
        "capped_frame_count": len(capped),
        "selected_frames": capped,
        "effective_frame_end": effective_end,
        "duration_seconds": _duration(row, len(frames), args),
        "policy": "only animations above max_frames are evenly sampled; GIF timing preserves source duration",
    }
    return capped


def _delay_plan_for_meta(row, frame_count):
    meta = row.get("_uniform_cap_meta") or {}
    if not meta:
        return None
    total_seconds = float(meta.get("duration_seconds") or 0.0)
    frame_count = max(1, int(frame_count or 1))
    if total_seconds <= 0:
        return None
    delays = []
    previous_cs = 0
    for index in range(frame_count):
        next_cs = max(previous_cs + 1, round((index + 1) * total_seconds * 100.0 / frame_count))
        delays.append(next_cs - previous_cs)
        previous_cs = next_cs
    return delays


def _gif_delay_plan_cs_for_row(row, frame_count, args):
    delays = _delay_plan_for_meta(row, frame_count)
    if delays:
        return delays
    return _original_gif_delay_plan(row, frame_count, args)


def _gif_delay_cs_for_row(row, frame_count, args):
    delays = _delay_plan_for_meta(row, frame_count)
    if delays:
        return round(sum(delays) / max(1, len(delays)), 3)
    return _original_gif_delay(row, frame_count, args)


anchor.base.selected_frames = _selected_frames
anchor.base.gif_delay_plan_cs_for_row = _gif_delay_plan_cs_for_row
anchor.base.gif_delay_cs_for_row = _gif_delay_cs_for_row


def _mesh_data_name(obj):
    data = getattr(obj, "data", None)
    return getattr(data, "name", "") if data else ""


def _hide_old_weapon_shield_meshes(meshes):
    kept = []
    hidden = []
    for obj in meshes:
        data_name = _mesh_data_name(obj).lower()
        obj_name = obj.name.lower()
        is_old_shield = data_name.startswith("cylinder") or (
            "shield" in obj_name and not data_name.startswith(("spear", "sm_sword", "sword"))
        )
        if is_old_shield:
            obj.hide_viewport = True
            obj.hide_render = True
            hidden.append(
                {
                    "object": obj.name,
                    "data": _mesh_data_name(obj),
                    "reason": "hide old shield mesh from accepted weapon_fbx to avoid double shield",
                }
            )
        else:
            kept.append(obj)
    return kept, hidden


def _prepare_scene(row):
    if row.get("render_mode") != "human_plus_accepted_weapon_plus_full_shield_only":
        return _original_prepare_scene(row)
    anchor.view.clear_scene()
    human_fbx = anchor.base.abs_path(row.get("human_fbx") or row.get("human_mesh_fbx"))
    weapon_fbx = anchor.base.abs_path(row.get("weapon_fbx") or row.get("accepted_weapon_fbx") or row.get("fbx"))
    shield_fbx = anchor.base.abs_path(row.get("shield_fbx"))
    if not human_fbx or not human_fbx.exists():
        raise RuntimeError(f"missing human FBX: {human_fbx}")
    if not weapon_fbx or not weapon_fbx.exists():
        raise RuntimeError(f"missing accepted weapon FBX: {weapon_fbx}")
    if not shield_fbx or not shield_fbx.exists():
        raise RuntimeError(f"missing shield-only FBX: {shield_fbx}")

    human_objects, human_armature = anchor.view.import_fbx(human_fbx)
    weapon_objects, weapon_armature = anchor.view.import_fbx(weapon_fbx)
    shield_objects, shield_armature = anchor.view.import_fbx(shield_fbx)
    weapon_conversion = anchor.base.apply_coordinate_conversion(weapon_objects, row.get("weapon_x_rotation_degrees", 0.0))
    shield_conversion = anchor.base.apply_coordinate_conversion(shield_objects, row.get("weapon_x_rotation_degrees", 0.0))

    human_meshes, hidden_human = anchor.view.visible_meshes(human_objects)
    weapon_meshes_raw, hidden_weapon = anchor.view.visible_meshes(weapon_objects)
    shield_meshes, hidden_shield = anchor.view.visible_meshes(shield_objects)
    weapon_meshes, hidden_old_shield = _hide_old_weapon_shield_meshes(weapon_meshes_raw)
    meshes = human_meshes + weapon_meshes + shield_meshes
    if not human_meshes:
        raise RuntimeError("human FBX has no visible mesh")
    if not weapon_meshes:
        raise RuntimeError("accepted weapon FBX has no visible spear/sword mesh after old shield filter")
    if not shield_meshes:
        raise RuntimeError("shield-only FBX has no visible shield mesh")
    anchor.view.apply_review_materials(meshes)
    animated = [
        obj
        for obj in [human_armature, weapon_armature, shield_armature, *human_objects, *weapon_objects, *shield_objects]
        if obj
    ]
    start, end = anchor.view.frame_range(animated)
    bpy.context.scene.frame_start = start
    bpy.context.scene.frame_end = end
    return {
        "meshes": meshes,
        "hidden_collision_mesh_names": hidden_human + hidden_weapon + hidden_shield + hidden_old_shield,
        "frame_start": start,
        "frame_end": end,
        "source": {
            "human_fbx": str(human_fbx),
            "weapon_fbx": str(weapon_fbx),
            "shield_fbx": str(shield_fbx),
            "coordinate_space_conversion": weapon_conversion,
            "shield_coordinate_space_conversion": shield_conversion,
            "hidden_old_shield_meshes": hidden_old_shield,
            "full12_fixed_mount_route": (
                "accepted full_12fps human_fbx + accepted spear/sword weapon_fbx + "
                "full UE runtime socket_then_relative Shield_Mesh-only FBX"
            ),
        },
    }


def _render_row(row, frame_profile, project_scale, args, view_config):
    result = _original_render_row(row, frame_profile, project_scale, args, view_config)
    if row.get("render_mode") == "human_plus_accepted_weapon_plus_full_shield_only":
        old_gif = anchor.base.abs_path(result.get("gif"))
        if old_gif and old_gif.exists() and old_gif.name.endswith("_direct_mesh_anchor_view_v1.gif"):
            new_gif = old_gif.with_name(old_gif.name.replace("_direct_mesh_anchor_view_v1.gif", "_fixed_mount_anchor_view_v1.gif"))
            old_contact = old_gif.with_name(old_gif.stem + "_contact.png")
            new_contact = new_gif.with_name(new_gif.stem + "_contact.png")
            old_gif.rename(new_gif)
            if old_contact.exists():
                old_contact.rename(new_contact)
            result["gif"] = anchor.safe_rel(new_gif)
            if new_contact.exists():
                result["contact"] = anchor.safe_rel(new_contact)
        result["fixed_mount_route"] = "full12 Essential accepted weapon + UE shield-only socket_then_relative"
    return result


anchor.base.prepare_scene = _prepare_scene
anchor.render_row = _render_row


if __name__ == "__main__":
    anchor.main()
