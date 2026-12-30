"""Small synthetic renders only. No media or production state leaves the temp folder."""
from fractions import Fraction
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/animation-causality-review/scripts"
sys.path.insert(0, str(SCRIPT))
import compare_motion as motion
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vfx_skills.replay import matched_evidence
from vfx_skills.runtime import file_hash


@unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "requires FFmpeg")
class ComparisonTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="two views ")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.out = self.folder / "review clip.mp4"
        self.left = self.make("first", [40, 60, 80, 100, 120])
        self.right = self.make("last", [160, 180, 200, 220])

    def make(self, name, levels, width=32, fps="24", gap=False):
        path = self.folder / (name + ".mp4")
        # A dark left strip reveals accidental crop or scale changes.
        pixels = b"".join((bytes(8) + bytes([v]) * (width - 8)) * 16 for v in levels)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt",
                        "gray", "-s", f"{width}x16", "-r", fps, "-i", "pipe:0",
                        "-vf", "setpts='if(gte(N,2),N+1,N)'" if gap else "null",
                        "-fps_mode", "passthrough", "-c:v", "libx264", "-crf", "0", str(path)],
                       input=pixels, check=True)
        return path

    def test_sync_crop_quarter_and_order(self):
        report = motion.compare(self.left, self.right, self.out, 103, 105,
                                before_first=101, after_first=103, crop=(8, 0, 24, 16), quarter=True)
        self.assertEqual(report["pairs"], 3)
        self.assertEqual(motion.inspect(self.out), ((48, 16), 6, 3))
        decoded = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(self.out),
                                           "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"])
        for i, pair in enumerate(((80, 160), (100, 180), (120, 200))):
            for side, expected in enumerate(pair):
                self.assertAlmostEqual(decoded[i * 48 * 16 + side * 24 + 2], expected, delta=4)

    def test_full_frame_fractional_rate_and_no_overwrite(self):
        a, b = [self.make(name, [32, 64, 96], fps="24000/1001") for name in ("a", "b")]
        motion.compare(a, b, self.out, 1, 3)
        self.assertEqual(motion.inspect(self.out), ((64, 16), Fraction(24000, 1001), 3))
        original = self.out.read_bytes()
        with self.assertRaisesRegex(ValueError, "new"):
            motion.compare(a, b, self.out, 1, 2)
        self.assertEqual(original, self.out.read_bytes())

    def test_incomplete_or_incompatible_inputs_leave_no_output(self):
        for options in (dict(end=5), dict(end=3, after_first=2), dict(end=2, crop=(8, 0, 28, 8)),
                        dict(end=2, crop=(1, 0, 16, 8)), dict(end=0)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                motion.compare(self.left, self.right, self.out, start=1, **options)
        for k, kw in enumerate([{"width": 48}, {"fps": "30"}, {"gap": True}]):
            bad = self.make(f"bad{k}", [50, 70, 80, 100], **kw)
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                motion.compare(self.left, bad, self.out, 1, 3)
        self.assertFalse(self.out.exists())

    def test_receipt_does_not_certify_retimed_events(self):
        report = motion.compare(self.left, self.right, self.out, 1, 3)
        info = dict(report=report, camera_matched=None, retimed=True)
        sha = file_hash(self.right)
        result = matched_evidence(info, sha, self.folder)
        self.assertEqual(len(result["gaps"]), 2)
        self.assertEqual(result["scope"], "diagnostic only")
        info.update(camera_matched=True, event_alignment="align the first release")
        self.assertFalse(matched_evidence(info, sha, self.folder)["gaps"])
        with self.assertRaisesRegex(ValueError, "wrong"):
            matched_evidence(info, file_hash(self.left), self.folder)
        self.out.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            matched_evidence(info, sha, self.folder)

    def test_cli_from_separate_directory_and_one_frame(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT / "compare_motion.py"), self.left.name,
             self.right.name, self.out.name, "--start", "3", "--end", "3"],
            cwd=self.folder, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(motion.inspect(self.out), ((64, 16), 24, 1))
