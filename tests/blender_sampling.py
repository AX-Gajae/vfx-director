"""Integration test in a disposable factory-startup Blender process only."""
from pathlib import Path
import sys
import tempfile

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sample_motion import sample
from vfx_skills.motion import diagnose
from vfx_skills.runtime import read_json

assert not bpy.data.filepath, "Start an isolated factory scene"
spec = read_json(ROOT / "examples/markers.json")
scene = bpy.context.scene
for name, position in {"Stage": (0, 0, 0), "Heel.L": (0, 0, 0), "Elbow.R": (0, 0, 0),
                       "Wrist.R": (1, 0, 0), "Palm.R": (2, 0, 0)}.items():
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    obj.location = position
heel = bpy.data.objects["Heel.L"]
floor = bpy.data.objects["Stage"]
heel.parent = floor
for frame, offset in enumerate((0, 0, 0, .002), 10):
    floor.location.x = frame / 20
    floor.keyframe_insert("location", frame=frame)
    heel.location.x = offset
    heel.keyframe_insert("location", frame=frame)
scene.frame_set(6)

with tempfile.TemporaryDirectory() as tmp:
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(tmp) / "sample.blend"))
    packet = sample(Path(tmp) / "sample.blend", spec)
    report = diagnose(packet["tracks"])
    assert bpy.context.scene.frame_current == 6
    foot, wrist = report["evidence"]
    assert max(x["drift_mm"] for x in foot["measurements"][:2]) < .001
    assert abs(foot["measurements"][2]["drift_mm"]-2) < .001
    assert [i["code"] for i in foot["issues"]] == ["support_drift", "event_order"]
    assert wrist["measurements"][1]["bend_deg"] == 0 and not wrist["issues"]
    spec["tracks"][0]["markers"]["point"] = "Missing"
    try:
        sample(Path(tmp) / "sample.blend", spec)
        raise AssertionError("Missing marker accepted")
    except ValueError as exc:
        assert "Missing marker" in str(exc), str(exc)
    assert bpy.context.scene.frame_current == 6
    print("PASS: evaluated motion, moving support, angle, missing marker and frame restoration")
