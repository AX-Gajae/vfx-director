"""Run both synthetic shots through dispatch, blind checks, feedback and scoring."""
from pathlib import Path
import json
import shutil
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vfx_skills import crew, replay


def demo(source, dest):
    dest.mkdir()
    for name in ("pose.json", "film_state.json", "observations.json", "prediction.json"):
        shutil.copyfile(source / name, dest / name)
    state = dest / "film_state.json"
    first = crew.handoff("blender", "review", ["human_motion", "decision"], state)
    review = replay.run(SimpleNamespace(action="forecast", state=state, revision=0, prediction=dest / "prediction.json",
                                        input=dest / "observations.json"))["record"]
    second = crew.handoff("blender", "feedback", [], state)
    # The reply file never enters the review workspace until the forecast is saved.
    shutil.copyfile(source / "scoped-reply.json", dest / "reply.json")
    response = replay.run(SimpleNamespace(action="feedback", state=state, revision=1, input=dest / "reply.json"))
    score = replay.run(SimpleNamespace(action="score", state=state))
    return dict(shot=source.name, owners=[first["agent"], second["agent"], response["next_action"]["agent"]],
                review_skills=first["skills"], prediction=review["prediction"]["signals"],
                comparison=score["rule_baseline"]["results"][0],
                scoped=score["predictions"][0]["cases"][0],
                next_action=response["next_action"])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="shot demo ") as tmp:
        examples = ROOT / "examples/replay"
        rows = [demo(examples / name, Path(tmp) / name) for name in ("turn", "receive")]
        print(json.dumps({"data": "synthetic protocol check only", "shots": rows}, indent=2))
