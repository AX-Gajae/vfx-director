"""Run via an isolated background Blender process on a saved scene. Sample named markers into a review packet."""
import argparse
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vfx_skills.motion import diagnose, label, number, require
from vfx_skills.replay import provenance
from vfx_skills.runtime import file_hash, read_json, write_new


def evaluated(graph, name):
    obj = bpy.context.view_layer.objects.get(label(name))
    require(obj is not None, f"Missing marker in active view layer: {name}")
    return obj.evaluated_get(graph).matrix_world.copy()


def sample(path, spec):
    require(bpy.app.background, "Use an isolated Blender background process")
    path = path.resolve(strict=True)
    sha = file_hash(path)
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False)
    require(Path(bpy.data.filepath).resolve() == path, "Failed to load the requested file")
    scene = bpy.context.scene
    scale = number(spec["mm_per_unit"])
    require(scale > 0, "Set a positive measured mm_per_unit")
    first, last = spec["range"]
    require(type(first) is int and type(last) is int and 0 <= first < last, "Invalid inclusive range")
    tracks = []
    for item in spec["tracks"]:
        mode = item["mode"]
        require(mode in {"plant", "wrist"}, "Unknown measurement mode")
        if mode == "plant":
            begin, end = item["planted_range"]
            require(first <= begin <= end <= last, "Mark the support interval in the sample range")
        track = {key: item[key] for key in ("actor", "site", "mode", "limit")}
        track.update(space="support_local_mm" if mode == "plant" else "world_mm", frames=[])
        if "order" in item:
            track["order"] = item["order"]
        tracks.append(track)

    original = scene.frame_current, scene.frame_subframe
    try:
        for frame in range(first, last+1):
            scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            for item, track in zip(spec["tracks"], tracks):
                row = dict(frame=frame, visible=frame not in item.get("exclude", []))
                track["frames"].append(row)
                if not row["visible"]:
                    continue
                markers = item["markers"]
                if item["mode"] == "plant":
                    # A rigid support marker is the frame of reference, not a scaled mesh.
                    base = evaluated(graph, markers["support"])
                    m = base.to_3x3()
                    err = m.transposed() @ m
                    require(m.determinant() > 0 and all(abs(err[i][j]-int(i == j)) < 1e-5
                            for i in range(3) for j in range(3)), "Use a rigid unit-scale support marker")
                    point = evaluated(graph, markers["point"]).translation
                    begin, end = item["planted_range"]
                    row.update(point=list((base.inverted() @ point) * scale), planted=begin <= frame <= end)
                else:
                    for key in ("elbow", "wrist", "palm"):
                        row[key] = list(evaluated(graph, markers[key]).translation * scale)
    finally:
        scene.frame_set(original[0], subframe=original[1])
    require(file_hash(path) == sha, "Scene changed during sampling")
    diagnose(tracks)
    report = dict(target=label(spec["target"]), sha256=sha, references=spec["references"],
                  preserve=spec["preserve"], tracks=tracks,
                  tools=[dict(tool="Blender " + bpy.app.version_string,
                              method="Evaluated object origins. Support and event intervals are annotations.",
                              status="success", result=f"Frames {first}-{last}. No surface or visibility test.",
                              scene=scene.name, mm_per_unit=scale, inputs=spec["tracks"])])
    provenance(report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("spec", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    write_new(args.out, sample(args.scene, read_json(args.spec)))
    print("Sampled", args.out)
