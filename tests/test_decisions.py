"""Regression tests for separate outcomes, data cutoffs and evidence boundaries."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
import audit_decisions
from vfx_skills import decisions, replay
from vfx_skills.runtime import read_json


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.path = ROOT / "examples/replay/turn/film_state.json"
        self.state = read_json(self.path)
        self.notes = read_json(self.path.with_name("observations.json"))
        self.prediction = read_json(self.path.with_name("prediction.json"))
        self.reply = read_json(self.path.with_name("scoped-reply.json"))

    def register(self):
        return replay.freeze(self.state, self.path, self.notes, self.prediction)

    def finish(self):
        replay.actual(self.state, self.path, self.reply)
        return replay.score(self.state)["predictions"][0]

    def test_rule_is_not_user(self):
        self.prediction["signals"].update(retain=[], change=[], request_view=[["camera", "profile", "show", "turn"]])
        row = self.register()
        self.assertEqual(row["rule_baseline"]["action"], "revise")
        self.assertFalse(row["automation_authorized"])
        self.assertEqual(row["prediction"]["signals"]["change"], [])
        self.assertFalse(self.finish()["cases"][0]["exact"])

    def test_rule_only_never_enters_prediction_score(self):
        replay.freeze(self.state, self.path, self.notes)
        result = replay.score(self.state)
        self.assertEqual(result["predictions"], [])
        self.assertEqual(result["without_prediction"], 1)

    def test_mixed_and_direction_mismatch(self):
        self.prediction["signals"]["change"][0][2] = "settle-later"
        self.register()
        scores = self.finish()
        self.assertEqual(scores["axes"]["change"]["mention_tp"], 1)
        self.assertEqual(scores["axes"]["change"]["directive_precision"], .5)
        self.assertEqual(scores["axes"]["retain"]["mention_tp"], 1)
        self.assertEqual(scores["retain_and_change"]["tp"], 1)
        self.assertEqual(scores["exact"], 0)
        self.assertIsNone(scores["axes"]["change"]["balanced_accuracy"])

    def test_incomplete_evidence_does_not_authorize_edit(self):
        self.notes["tracks"] = []
        self.prediction["signals"]["request_view"] = None
        self.reply["signals"]["request_view"] = [["camera", "side", "show", "turn"]]
        self.assertEqual(self.register()["verdict"], "unverified")
        scores = self.finish()
        self.assertEqual(scores["axes"]["request_view"]["abstained"], 1)
        self.assertEqual(scores["axes"]["request_view"]["coverage"], 0)
        self.assertIsNone(scores["exact_rate"])
        self.assertEqual(self.state["stage"], "review")
        self.assertTrue(self.state["decisions"][-1]["signals"]["request_view"])
        self.assertIsNone(self.state["next_action"])

    def test_unknown_is_not_negative(self):
        self.reply["signals"]["change"] = None
        self.register()
        scores = self.finish()
        self.assertEqual(scores["axes"]["change"]["unlabeled"], 1)
        self.assertEqual(scores["retain_and_change"]["scored"], 0)
        self.assertEqual(scores["fully_scored"], 0)

    def test_scope_mismatch(self):
        self.register()
        self.reply.update(scope="final film")
        with self.assertRaisesRegex(ValueError, "scope"):
            self.finish()

    def test_timestamp_and_history(self):
        for key, value in [("sha256", self.prediction["sha256"]), ("lineage", "turn"),
                           ("replied_at", self.prediction["presented_at"]), ("replied_at", "2023-01-01")]:
            prior = dict(sha256="f"*64, lineage="unrelated", replied_at="2023-01-01T00:00:00Z")
            prior[key] = value
            self.prediction["history"] = [prior]
            with self.assertRaises(ValueError):
                self.register()
        self.assertEqual(self.state["checks"], [])

    def test_cannot_backdate_prospective(self):
        self.prediction["mode"] = "prospective"
        self.register()
        with self.assertRaisesRegex(ValueError, "predates"):
            self.finish()
        self.assertFalse(self.state["decisions"])

    def test_modes_and_methods_never_pooled(self):
        self.prediction["mode"] = "prospective"
        with patch.object(replay, "now", return_value="2024-01-01T10:01:00Z"):
            row = self.register()
        result = self.finish()
        self.assertEqual(result["mode"], "prospective")
        self.assertEqual(result["exact"], 1)
        other = dict(row, prediction={**row["prediction"], "mode":"retrospective"})
        groups = decisions.evaluate([(other, None), (row, self.state["decisions"][0])])
        self.assertEqual(len(groups), 2)
        self.assertEqual(sum(g["pending"] for g in groups), 1)

    def test_label_change_detected(self):
        self.register()
        self.finish()
        self.state["decisions"][0]["change"] = []
        with self.assertRaisesRegex(ValueError, "Feedback changed"):
            replay.score(self.state)

    def test_nested_response_field_rejected(self):
        self.notes["tools"][0]["inputs"] = [{"actual_text": "later reply"}]
        with self.assertRaisesRegex(ValueError, "later feedback"):
            self.register()

    def test_known_response_in_prediction(self):
        self.prediction["feedback"] = self.reply
        with self.assertRaisesRegex(ValueError, "prediction fields"):
            self.register()

    def test_support_for_legacy_checks(self):
        row = replay.freeze(self.state, self.path, self.notes)
        row["method"] = replay.LEGACY
        row["forecast"] = row.pop("rule_baseline")
        del row["prediction"]
        row["seal"] = replay.seal(row)
        replay.actual(self.state, self.path, read_json(self.path.with_name("reply.json")))
        result = replay.score(self.state)
        self.assertEqual(result["predictions"], [])
        self.assertEqual(result["rule_baseline"]["action_matches"], 1)

    def test_retrospective_metrics_use_same_cases(self):
        result = audit_decisions.metrics([True, False, True, False], [.8, .8, .8, .8], .7)
        self.assertEqual(result["average_precision"], .5)
        self.assertEqual(result["accuracy"], result["always_positive_accuracy"])
        self.assertEqual(result["balanced_accuracy"], .5)
        self.assertIsNone(audit_decisions.metrics([False], [.2], .5)["recall"])

    def test_cross_axis_alert_conflicts(self):
        rows = [dict(rolling=(.6, .7, .4), fixed=(.2, .6, .1), truth=(False, True, False), changed=False)]
        result = audit_decisions.summarize(rows, [dict(limit=.5)]*3)
        self.assertEqual(result["rolling"]["conflicting_alerts"], 1)
        self.assertEqual(result["fixed"]["conflicting_alerts"], 0)
        self.assertEqual(result["always_change_only_exact"], 1)


if __name__ == "__main__":
    unittest.main()
