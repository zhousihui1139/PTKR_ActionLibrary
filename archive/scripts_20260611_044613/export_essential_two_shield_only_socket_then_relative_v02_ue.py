#!/usr/bin/env python3
import argparse
import json
import math
import os
import sys
import traceback
from datetime import datetime

import unreal


TEMP_SEQUENCE_DIR = "/Game/PTKR_Temp"
BODY_COMPONENT_NAME = "CharacterMesh0"
SHIELD_PARENT_SOCKET = "shield_l"
SHIELD_COMPONENT_NAME = "Shield_Mesh"


def safe_name(text):
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in str(text)).strip("_")


def prop(obj, name, default=None):
    try:
        return obj.get_editor_property(name)
    except Exception:
        return default


def obj_name(obj):
    try:
        return obj.get_name() if obj else ""
    except Exception:
        return str(obj) if obj else ""


def obj_path(obj):
    try:
        return obj.get_path_name() if obj else ""
    except Exception:
        return str(obj) if obj else ""


def load_asset(path):
    try:
        return unreal.EditorAssetLibrary.load_asset(path)
    except Exception:
        return None


def load_blueprint_class(path):
    base = path.split(".", 1)[0]
    try:
        cls = unreal.EditorAssetLibrary.load_blueprint_class(base)
        if cls:
            return cls
    except Exception:
        pass
    asset = load_asset(path)
    generated = prop(asset, "generated_class") if asset else None
    if generated:
        return generated
    raise RuntimeError("failed to load blueprint class: " + path)


def transform_values(transform):
    loc = transform.translation
    rot = transform.rotation.rotator()
    scale = transform.scale3d
    return [loc.x, loc.y, loc.z, rot.roll, rot.pitch, rot.yaw, scale.x, scale.y, scale.z]


def transform_row(transform):
    values = transform_values(transform)
    return {"loc": values[:3], "rot": values[3:6], "scale": values[6:9]}


def transform_has_pose(transform):
    values = transform_values(transform)
    return any(abs(value) > 0.0001 for value in values[:6])


def find_component(actor, name):
    for component in actor.get_components_by_class(unreal.ActorComponent):
        if obj_name(component) == name:
            return component
    raise RuntimeError("component not found: " + name)


def component_asset(component):
    for attr in ("static_mesh", "skeletal_mesh"):
        value = prop(component, attr)
        if value:
            return value
    for getter in ("get_static_mesh", "get_skeletal_mesh_asset"):
        try:
            value = getattr(component, getter)()
            if value:
                return value
        except Exception:
            pass
    return None


def component_relative_transform(component):
    try:
        return component.get_relative_transform()
    except Exception:
        return prop(component, "relative_transform")


def component_row(component):
    asset = component_asset(component)
    parent = None
    try:
        parent = component.get_attach_parent()
    except Exception:
        parent = prop(component, "attach_parent")
    try:
        socket = str(component.get_attach_socket_name())
    except Exception:
        socket = str(prop(component, "attach_socket_name", ""))
    return {
        "name": obj_name(component),
        "class": component.get_class().get_name(),
        "asset": obj_path(asset),
        "attach_parent": obj_name(parent),
        "attach_socket": socket,
        "relative": transform_row(component_relative_transform(component)),
        "world": transform_row(component.get_world_transform()),
    }


def frame_count_for_anim(anim):
    keys = int(prop(anim, "number_of_sampled_keys", 0) or 0)
    if keys > 1:
        return keys
    length = float(anim.get_play_length())
    return max(2, int(math.ceil(length * 30.0)) + 1)


def resolve_attach_pose(pose, attach_name):
    errors = []
    socket_transform = None
    try:
        socket_transform = pose.get_socket_pose(attach_name, unreal.AnimPoseSpaces.WORLD)
        if transform_has_pose(socket_transform):
            return socket_transform, {
                "source": "AnimPose.get_socket_pose",
                "space": "AnimPoseSpaces.WORLD",
                "fallback": "not_needed",
                "errors": [],
            }
        errors.append("socket_identity_or_missing")
    except Exception as exc:
        errors.append("socket:" + str(exc))
    try:
        bone_transform = pose.get_bone_pose(attach_name, unreal.AnimPoseSpaces.WORLD)
        if transform_has_pose(bone_transform):
            return bone_transform, {
                "source": "AnimPose.get_bone_pose",
                "space": "AnimPoseSpaces.WORLD",
                "fallback": "socket_identity_or_missing",
                "errors": errors,
            }
        errors.append("bone_identity_or_missing")
    except Exception as exc:
        errors.append("bone:" + str(exc))
    if socket_transform is not None:
        return socket_transform, {
            "source": "AnimPose.get_socket_pose",
            "space": "AnimPoseSpaces.WORLD",
            "fallback": "bone_unavailable_retained_socket_identity",
            "errors": errors,
        }
    raise RuntimeError("failed to resolve attach pose for " + attach_name + ": " + "; ".join(errors))


def ensure_sequence_dir():
    if not unreal.EditorAssetLibrary.does_directory_exist(TEMP_SEQUENCE_DIR):
        unreal.EditorAssetLibrary.make_directory(TEMP_SEQUENCE_DIR)


def make_sequence(name, frame_count):
    ensure_sequence_dir()
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    seq_name = "LS_PTKR_EssShieldV02_" + safe_name(name)[:58]
    path = TEMP_SEQUENCE_DIR + "/" + seq_name
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    seq = tools.create_asset(seq_name, TEMP_SEQUENCE_DIR, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    seq.set_display_rate(unreal.FrameRate(30, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(frame_count - 1)
    return seq


def add_channel_key(channel, frame, value):
    frame_number = unreal.FrameNumber(int(frame))
    attempts = [(frame_number, float(value)), (frame_number, float(value), 0.0)]
    last_exc = None
    for args in attempts:
        try:
            return channel.add_key(*args)
        except Exception as exc:
            last_exc = exc
    raise last_exc


def add_transform_track(binding, frame_values):
    track = binding.add_track(unreal.MovieScene3DTransformTrack)
    section = track.add_section()
    section.set_start_frame(0)
    section.set_end_frame(max(row["frame"] for row in frame_values))
    channels = section.get_all_channels()
    for row in frame_values:
        for channel, value in zip(channels[:9], row["values"]):
            add_channel_key(channel, row["frame"], value)
    return track


def spawn_static_actor(label, mesh):
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    actor.set_actor_label(label)
    component = actor.get_component_by_class(unreal.StaticMeshComponent)
    component.set_static_mesh(mesh)
    return actor


def sample_shield_tracks(row, bp_class, anim):
    source_actor = None
    try:
        source_actor = unreal.EditorLevelLibrary.spawn_actor_from_class(bp_class, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
        source_actor.set_actor_label("PTKR_EssShieldV02_Source_" + row["project"])
        try:
            source_actor.rerun_construction_scripts()
        except Exception:
            pass
        body_component = find_component(source_actor, BODY_COMPONENT_NAME)
        shield_component = find_component(source_actor, SHIELD_COMPONENT_NAME)
        shield_asset = component_asset(shield_component)
        if not shield_asset:
            raise RuntimeError("Shield_Mesh static mesh asset missing")
        relative = component_relative_transform(shield_component)
        frame_count = frame_count_for_anim(anim)
        length = float(anim.get_play_length())
        opts = unreal.AnimPoseEvaluationOptions()
        try:
            opts.set_editor_property("evaluation_type", unreal.AnimDataEvalType.RAW)
        except Exception:
            pass
        tracks = []
        samples = []
        for frame in range(frame_count):
            time_value = length * frame / max(1, frame_count - 1)
            pose = anim.get_anim_pose_at_time(time_value, opts)
            attach_world, attach_meta = resolve_attach_pose(pose, SHIELD_PARENT_SOCKET)
            # Unreal's Python Transform.multiply argument order is the same order used
            # by the accepted weapon evidence for component = socket_then_relative.
            # Passing (relative, attach_world) preserves the animated shield_l height
            # in the accepted human/weapon FBX coordinate space.
            world = unreal.Transform.multiply(relative, attach_world)
            tracks.append({"frame": frame, "values": transform_values(world)})
            if frame in {0, frame_count // 2, frame_count - 1}:
                samples.append(
                    {
                        "frame": frame,
                        "time": time_value,
                        "attach_socket": SHIELD_PARENT_SOCKET,
                        "attach_world": transform_row(attach_world),
                        "attach_pose_source": attach_meta,
                        "shield_relative": transform_row(relative),
                        "shield_world_character_mesh_space": transform_row(world),
                        "runtime_formula": "socket_then_relative_runtime",
                    }
                )
        return {
            "source_actor": obj_path(source_actor),
            "source_actor_label": source_actor.get_actor_label(),
            "body_component": component_row(body_component),
            "shield_component": component_row(shield_component),
            "shield_asset": obj_path(shield_asset),
            "frame_count": frame_count,
            "sequence_length": length,
            "tracks": tracks,
            "samples": samples,
        }
    finally:
        if source_actor:
            try:
                unreal.EditorLevelLibrary.destroy_actor(source_actor)
            except Exception:
                pass


def export_target(row, output_root, runtime_probe_evidence):
    result = dict(row)
    result["render_mode"] = "shield_only_fbx_character_mesh_space"
    result["shield_export_route"] = "AnimPose shield_l socket_then_relative Shield_Mesh-only FBX in accepted human/weapon FBX coordinate space"
    spawned = []
    try:
        anim = load_asset(row["anim"])
        if not anim:
            raise RuntimeError("failed to load anim: " + row["anim"])
        blueprint = row.get("blueprint") or row.get("shield_blueprint") or ""
        if not blueprint:
            # v01 evidence stores the authoritative Blueprint path per project.
            evidence_path = row.get("shield_evidence", "")
            if evidence_path and os.path.exists(evidence_path):
                with open(evidence_path, "r", encoding="utf-8") as handle:
                    blueprint = json.load(handle).get("blueprint", "")
        if not blueprint:
            raise RuntimeError("missing blueprint path for " + row.get("project", ""))
        sampled = sample_shield_tracks(row, load_blueprint_class(blueprint), anim)
        seq = make_sequence(row["id"], sampled["frame_count"])
        mesh = load_asset(sampled["shield_asset"])
        if not mesh:
            raise RuntimeError("failed to load shield mesh: " + sampled["shield_asset"])
        actor = spawn_static_actor("PTKR_EssShieldV02_Shield_" + row["anim_asset_name"], mesh)
        spawned.append(actor)
        binding = seq.add_possessable(actor)
        track = add_transform_track(binding, sampled["tracks"])

        target_dir = os.path.join(output_root, "shield_only_fbx", row["project"], safe_name(row["id"]))
        os.makedirs(target_dir, exist_ok=True)
        fbx_path = os.path.join(target_dir, safe_name(row["id"]) + "_shield_only_socket_then_relative_v02.fbx")
        evidence_path = os.path.join(target_dir, safe_name(row["id"]) + "_shield_only_socket_then_relative_v02_evidence.json")
        evidence = {
            "schema_version": "ptkr.essential_two.shield_only_socket_then_relative.v02",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "project": row.get("project"),
            "blueprint": blueprint,
            "anim": row.get("anim"),
            "frame_count": sampled["frame_count"],
            "sequence_length": sampled["sequence_length"],
            "source_actor": sampled["source_actor"],
            "source_actor_label": sampled["source_actor_label"],
            "body_component": sampled["body_component"],
            "shield_component": sampled["shield_component"],
            "samples": sampled["samples"],
            "runtime_formula": "socket_then_relative_runtime",
            "coordinate_space": "CharacterMesh0 / accepted human_fbx+weapon_fbx FBX space",
            "runtime_probe_evidence": runtime_probe_evidence,
            "no_manual_subject_or_attachment_transform": True,
        }
        options = unreal.FbxExportOption()
        try:
            options.ascii = False
        except Exception:
            pass
        params = unreal.SequencerExportFBXParams(
            unreal.EditorLevelLibrary.get_editor_world(),
            seq,
            seq,
            [binding],
            [track],
            options,
            fbx_path,
        )
        ok = unreal.SequencerTools.export_level_sequence_fbx(params)
        with open(evidence_path, "w", encoding="utf-8") as handle:
            json.dump(evidence, handle, ensure_ascii=False, indent=2)
        exists = os.path.exists(fbx_path)
        result.update(
            {
                "status": "exported" if bool(ok) and exists and os.path.getsize(fbx_path) > 0 else "export_failed",
                "shield_fbx": fbx_path,
                "fbx": fbx_path,
                "export_ok": bool(ok),
                "fbx_exists": exists,
                "fbx_size": os.path.getsize(fbx_path) if exists else 0,
                "shield_evidence": evidence_path,
                "sequence": obj_path(seq),
                "frame_count": sampled["frame_count"],
                "sequence_length": sampled["sequence_length"],
                "runtime_formula": "socket_then_relative_runtime",
                "runtime_probe_evidence": runtime_probe_evidence,
            }
        )
    except Exception as exc:
        result.update({"status": "error", "error": str(exc), "traceback": traceback.format_exc()})
    finally:
        for actor in spawned:
            try:
                unreal.EditorLevelLibrary.destroy_actor(actor)
            except Exception:
                pass
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--runtime-probe-evidence", default="")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else None)

    with open(args.source, "r", encoding="utf-8") as handle:
        source = json.load(handle)
    os.makedirs(args.output_root, exist_ok=True)
    rows = []
    for row in source.get("rows", []):
        rows.append(export_target(row, args.output_root, args.runtime_probe_evidence))
    manifest = {
        "schema_version": "ptkr.essential_two.shield_only_socket_then_relative.v02.manifest",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": args.source,
        "output_root": args.output_root,
        "runtime_probe_evidence": args.runtime_probe_evidence,
        "rows": rows,
        "summary": {
            "targets": len(rows),
            "exported": sum(1 for row in rows if row.get("status") == "exported"),
            "errors": sum(1 for row in rows if row.get("status") != "exported"),
        },
    }
    with open(args.report, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
    print(json.dumps(manifest["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
