from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vfx_skills import crew, replay
from vfx_skills.runtime import file_hash, read_json, atomic_json


class ProductionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="finish test ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "shot"
        shutil.copytree(ROOT / "examples/finish", self.folder)
        self.path = self.folder / "film_state.json"
        self.state = read_json(self.path)

    def next(self):
        atomic_json(self.path, self.state)
        before = file_hash(self.path)
        result = crew.handoff("higgsfield", "next", [], self.path)
        self.assertEqual(before, file_hash(self.path))
        return result

    def test_resume_only_missing_work(self):
        result = self.next()
        self.assertEqual(result["stage"], "prompt")
        self.assertEqual(result["skills"], ["visual-video"])
        self.assertEqual(result["progress"]["focus"]["id"], "prompt-v1")
        self.assertEqual(result["progress"]["verified"][0]["id"], "beats-v1")
        self.assertFalse(result["progress"]["ready_for_handoff"])

    def test_changed_or_missing_output(self):
        file = self.folder / "beats.md"
        file.write_text("different")
        report = self.next()["progress"]
        self.assertEqual(report["focus"]["reason"], "reconcile_version")
        self.assertEqual(len(report["remaining"]), 2)
        file.unlink()
        self.assertEqual(self.next()["progress"]["focus"]["reason"], "recover_or_recreate")

    def test_selective_retest(self):
        first = self.state["brief"]["outputs"][0]
        first["checks"].append("extra")
        extra = {**self.state["checks"][0], "id": "extra"}
        self.state["checks"].append(extra)
        for key, value, reason in (("currency", "stale", "stale"), ("sha256", "obsolete", "stale"),
                                   ("verdict", "failed", "failed"), ("evidence", "", "unverified"),
                                   ("targets", ["other"], "stale"), ("rule_baseline", {}, "missing")):
            with self.subTest(key=key):
                extra[key] = value
                result = self.next()["progress"]["focus"]
                self.assertEqual(result["outstanding"], {"extra": reason})
                self.assertEqual(result["reuse"], ["beat-order"])
                extra.clear()
                extra.update(self.state["checks"][0], id="extra")

    def test_handoff_after_every_requested_result(self):
        prompt = self.folder / "prompt.md"
        prompt.write_text("Fixed camera. Stop, show the key, receive it.")
        sha = file_hash(prompt)
        self.state["artifacts"].append(dict(id="prompt-v1", path=prompt.name, sha256=sha))
        self.assertEqual(self.next()["progress"]["focus"]["outstanding"], {"prompt-scope": "missing"})
        self.state["checks"].append(dict(id="prompt-scope", targets=["prompt-v1"], sha256=sha,
                                         currency="current", coverage="prompt", evidence="all beats and camera",
                                         verdict="verified_for_scope"))
        done = self.next()
        self.assertTrue(done["progress"]["ready_for_handoff"])
        self.assertEqual(len(done["progress"]["verified"]), 2)
        self.assertEqual(done["stage"], "deliver")
        self.state["open_issues"] = ["Updated timing request"]
        self.assertFalse(self.next()["progress"]["ready_for_handoff"])

    def test_not_pinned_to_old_feedback(self):
        self.state["brief"].pop("outputs")
        self.state.update(stage="prompt", next_action={"task": "write prompt"})
        self.assertEqual(self.next()["stage"], "prompt")
        self.state["stage"] = "feedback"
        self.assertNotEqual(self.next()["stage"], "feedback")

    def test_scoring_never_overrides_live_production(self):
        path = ROOT / "examples/replay/turn/film_state.json"
        state = read_json(path)
        action = {"task": "Finish authorized render", "agent": "vfx_delivery"}
        state.update(stage="render", next_action=action)
        replay.freeze(state, path, read_json(path.with_name("observations.json")),
                      read_json(path.with_name("prediction.json")))
        self.assertEqual((state["stage"], state["next_action"]), ("render", action))
        replay.actual(state, path, read_json(path.with_name("scoped-reply.json")))
        self.assertEqual((state["stage"], state["next_action"]), ("render", action))
        self.assertEqual(replay.score(state)["predictions"][0]["exact"], 1)

    def test_unsupported_routes_and_ambiguous_records(self):
        with self.assertRaises(ValueError):
            crew.handoff("higgsfield", "next", [], None)
        self.state["artifacts"].append(self.state["artifacts"][0].copy())
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.next()
        self.state["artifacts"].pop()
        self.state["brief"]["outputs"][1]["stage"] = "build"
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            self.next()


if __name__ == "__main__":
    unittest.main()
