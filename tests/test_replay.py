import copy
import json
from pathlib import Path
import shutil
from subprocess import run
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vfx_skills import catalog, crew, motion, replay
from vfx_skills.runtime import atomic_json, file_hash, read_json

EXAMPLES = ROOT / "examples/replay"


def fixture(name="turn"):
    return read_json(EXAMPLES / name / "observations.json")


class CrewTests(unittest.TestCase):
    def test_all_routes_and_specialists_reach_registered_files(self):
        config = read_json(ROOT / "config/workflow.json")
        owners = set()
        for backend, stages in config["routes"].items():
            for stage in stages:
                packet = crew.handoff(backend, stage, config["specialists"])
                self.assertEqual(packet["backend"], backend)
                owners.add(packet["agent"])
                self.assertEqual(len(set(packet["read"])), len(packet["skills"]))
                self.assertTrue(packet["return_fields"])
                self.assertTrue((ROOT / packet["profile"]).is_file())
        self.assertEqual(set(crew.roles()), owners)

    def test_read_only_handoff(self):
        path = EXAMPLES / "receive/film_state.json"
        before = file_hash(path)
        packet = crew.handoff("blender", "review", ["human_motion", "decision"], path)
        self.assertEqual(file_hash(path), before)
        self.assertEqual(packet["agent"], "vfx_reviewer")
        self.assertIn("shot-decision-replay", packet["skills"])
        self.assertNotIn("decisions", packet["context"])
        self.assertNotIn("next_action", packet["context"])
        self.assertNotIn("reply", json.dumps(packet))

    def test_wrong_backend(self):
        with self.assertRaises(ValueError):
            crew.handoff("hybrid", "review", [], EXAMPLES / "turn/film_state.json")
        with self.assertRaises(ValueError):
            crew.handoff("higgsfield", "build")

    def test_generated_profiles(self):
        if sys.version_info >= (3, 11):
            import tomllib
            for path, expected in crew.profiles():
                profile = tomllib.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(profile["name"], path.stem)
                self.assertEqual(set(profile), {"name", "description", "developer_instructions"})
                self.assertIn("SKILL.md", profile["developer_instructions"])
        self.assertTrue(catalog.validate()["passed"])

    def test_no_orphan_route(self):
        config = read_json(ROOT / "config/workflow.json")
        config["routes"]["hybrid"]["unknown"] = ["missing"]
        self.assertEqual(len(crew.validate_profiles(config)), 2)


class GeometryTests(unittest.TestCase):
    def test_drift_accumulates_and_both_events_are_tested(self):
        report = motion.diagnose(fixture()["tracks"])
        self.assertEqual([cue[-1] for cue in report["rule_baseline"]["cues"]], ["event_order", "support_drift"])
        self.assertEqual(report["evidence"][0]["issues"][0]["drift_mm"], 2.1)

    def test_wrist_counterfactual(self):
        result = motion.diagnose(fixture("receive")["tracks"])
        last = result["evidence"][0]["measurements"][-1]
        self.assertGreater(last["bend_deg"], 130)
        self.assertGreater(last["hold_forearm_deg"], 130)
        self.assertLess(last["hold_palm_deg"], 30)
        self.assertEqual(result["rule_baseline"]["cues"], [["carrier", "right-wrist", "wrist_bend"]])

    def test_support_release_resets_anchor(self):
        t = fixture()["tracks"][0]
        t["frames"][2]["planted"] = False
        del t["order"]
        self.assertEqual(motion.diagnose([t])["rule_baseline"]["action"], "keep")

    def test_no_bridging_unknown_cut_or_unseen_event(self):
        for cause in ("skip", "hidden", "projection", "missing"):
            t = fixture()["tracks"][0]
            if cause == "skip":
                t["frames"].pop(1)
            elif cause == "hidden":
                t["frames"][1]["visible"] = False
            elif cause == "projection":
                t["space"] = "screen_px"
            else:
                t["limit"] = 10
                t["order"]["before_frame"] = None
            self.assertEqual(motion.diagnose([t])["rule_baseline"]["action"], "inspect", cause)

    def test_unusable_wrist(self):
        t = fixture("receive")["tracks"][0]
        row = t["frames"][-1]
        row["wrist"] = row["elbow"]
        self.assertEqual(motion.diagnose([t])["rule_baseline"]["action"], "inspect")

    def test_numeric_and_temporal_validation(self):
        for bad in (float("inf"), -1, None, float("nan"), True):
            t = fixture()["tracks"][0]
            t["limit"] = bad
            with self.assertRaises(ValueError):
                motion.diagnose([t])
        t = fixture()["tracks"][0]
        t["frames"].reverse()
        with self.assertRaises(ValueError):
            motion.diagnose([t])

    def test_actor_and_site_identity(self):
        tracks = fixture()["tracks"]
        extra = copy.deepcopy(tracks[0])
        with self.assertRaises(ValueError):
            motion.diagnose([*tracks, extra])
        extra["actor"] = "partner"
        self.assertEqual(len(motion.diagnose([*tracks, extra])["rule_baseline"]["cues"]), 4)


class ReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="shot review ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "review A"
        shutil.copytree(EXAMPLES / "receive", self.folder)
        self.state = self.folder / "film_state.json"
        self.notes = self.folder / "observations.json"
        self.reply = self.folder / "reply.json"

    def call(self, action, *args, code=0):
        result = run([sys.executable, str(ROOT / "vfx.py"), "review", action, str(self.state), *map(str, args)],
                     cwd=self.folder, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        if code == 0:
            return json.loads(result.stdout)

    def forecast(self):
        return self.call("forecast", self.notes, "--revision", 0)

    def test_blind_then_feedback_keeps_disagreement(self):
        before = file_hash(self.state)
        self.assertEqual(self.call("inspect", self.notes)["rule_baseline"]["action"], "revise")
        self.assertEqual(before, file_hash(self.state))
        withheld = self.reply.rename(self.folder / "held-back")
        self.forecast()
        packet = crew.handoff("blender", "feedback", [], self.state)
        self.assertEqual(len(packet["context"]["reviews"]), 1)
        self.assertNotIn("rule_baseline", json.dumps(packet["context"]))
        self.assertNotIn("prediction", json.dumps(packet["context"]))
        self.assertEqual(self.call("score")["pending"], 1)
        withheld.rename(self.reply)
        self.call("feedback", self.reply, "--revision", 1)
        score = self.call("score")
        with self.assertRaisesRegex(ValueError, "Known feedback"):
            crew.handoff("blender", "review", ["decision"], self.state)
        self.assertEqual(score["rule_baseline"]["action_matches"], 1)
        self.assertEqual(score["rule_baseline"]["action_and_cues_matches"], 0)
        self.assertEqual(score["rule_baseline"]["results"][0]["missed"][0][-1], "gaze_timing")
        self.assertEqual(read_json(self.state)["decisions"][-1]["keep"], ["hand rise onset"])
        self.assertIsNone(read_json(self.state)["next_action"])
        self.call("feedback", self.reply, "--revision", 2, code=2)

    def test_both_exact_and_empty_outcomes(self):
        path = EXAMPLES / "turn/film_state.json"
        state = read_json(path)
        self.assertEqual(replay.score(state)["compared"], 0)
        replay.freeze(state, path, fixture())
        replay.actual(state, path, read_json(path.with_name("reply.json")))
        self.assertEqual(replay.score(state)["rule_baseline"]["action_and_cues_matches"], 1)

    def test_reject_late_prediction_or_wrong_version(self):
        state = read_json(self.state)
        state["decisions"].append({"target": "receive-v1"})
        with self.assertRaises(ValueError):
            replay.freeze(state, self.state, fixture("receive"))
        self.call("feedback", self.reply, "--revision", 0, code=2)
        self.forecast()
        self.call("forecast", self.notes, "--revision", 1, code=2)
        (self.folder / "pose.json").write_text("changed")
        self.call("feedback", self.reply, "--revision", 1, code=2)
        self.assertEqual(read_json(self.state)["revision"], 1)

    def test_stale_and_lock(self):
        original = file_hash(self.state)
        self.call("forecast", self.notes, "--revision", 9, code=2)
        self.state.with_name("film_state.json.lock").touch()
        self.call("forecast", self.notes, "--revision", 0, code=2)
        self.assertEqual(file_hash(self.state), original)

    def test_concurrent_write(self):
        with self.assertRaisesRegex(ValueError, "Concurrent"):
            with replay.edit(self.state, 0) as state:
                state["budget"] = 5
                other = read_json(self.state)
                other["budget"] = 7
                atomic_json(self.state, other)
        self.assertEqual(read_json(self.state)["budget"], 7)

    def test_tamper_detection(self):
        self.forecast()
        data = read_json(self.state)
        data["checks"][0]["rule_baseline"]["action"] = "keep"
        atomic_json(self.state, data)
        self.call("score", code=2)
        with self.assertRaises(ValueError):
            crew.handoff("blender", "feedback", [], self.state)
        self.call("feedback", self.reply, "--revision", 1, code=2)

    def test_provenance_and_target(self):
        for field in ("query", "tool", "reason"):
            notes = fixture("receive")
            notes["references"][0][field] = ""
            with self.assertRaises(ValueError):
                replay.provenance(notes)
        notes = fixture("receive")
        notes["tools"][0]["status"] = "failed"
        with self.assertRaises(ValueError):
            replay.provenance(notes)
        for field in ("sha256", "target", "feedback"):
            notes = fixture("receive")
            notes[field] = "wrong"
            with self.assertRaises(ValueError):
                replay.inspect(read_json(self.state), self.state, notes)

    def test_new_candidate_preserves_old_check(self):
        state = read_json(self.state)
        notes = fixture("receive")
        old = replay.freeze(state, self.state, notes)
        old_seal = old["seal"]
        path = self.folder / "pose-v2.json"
        path.write_text("another candidate")
        state["artifacts"].append(dict(id="v2", sha256=file_hash(path), path=path.name))
        state["current"]["candidate"] = "v2"
        notes.update(target="v2", sha256=file_hash(path))
        replay.freeze(state, self.state, notes)
        self.assertEqual([c["currency"] for c in state["checks"]], ["stale", "current"])
        self.assertEqual(replay.seal(old), old_seal)
        self.assertEqual(replay.score(state)["pending"], 2)


if __name__ == "__main__":
    unittest.main()
