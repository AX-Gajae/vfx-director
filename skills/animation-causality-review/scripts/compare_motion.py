"""Pair two existing renders on the same inclusive shot frames. Requires FFmpeg."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path


def run(command):
    proc = subprocess.run(command, text=True, capture_output=True, timeout=300)
    if proc.returncode or proc.stderr.strip():
        raise ValueError(proc.stderr[-800:] or f"{command[0]} failed")
    return proc.stdout


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect(path):
    """Require one stable, square-pixel CFR picture per decoded frame."""
    if not path.is_file():
        raise ValueError(f"Missing local video: {path.name}")
    doc = json.loads(run([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,avg_frame_rate,time_base,sample_aspect_ratio:"
        "stream_side_data=rotation:frame=best_effort_timestamp,width,height",
        "-of", "json", str(path.resolve()),
    ]))
    if not doc.get("streams") or not doc.get("frames"):
        raise ValueError(f"No decoded video in {path.name}")
    stream, frames = doc["streams"][0], doc["frames"]
    if (stream.get("sample_aspect_ratio", "1:1") not in {"1:1", "N/A"}
            or any(entry.get("rotation", 0) for entry in stream.get("side_data_list", []))):
        raise ValueError("Use upright square-pixel renders")
    fps = Fraction(stream["avg_frame_rate"])
    tick = Fraction(stream["time_base"])
    if fps <= 0 or tick <= 0:
        raise ValueError("Invalid frame rate or time base")
    size = stream["width"], stream["height"]
    origin = int(frames[0]["best_effort_timestamp"])
    for index, frame in enumerate(frames):
        if (frame["width"], frame["height"]) != size:
            raise ValueError(f"Frame size changed in {path.name}")
        elapsed = (int(frame["best_effort_timestamp"]) - origin) * tick
        # Allow container timestamp rounding, never a skipped or repeated frame time.
        if abs(elapsed * fps - index) > min(tick * fps, Fraction(1, 4)):
            raise ValueError(f"Irregular timestamp in {path.name} at decoded frame {index + 1}")
    return size, fps, len(frames)


def compare(before, after, output, start, end, before_first=1, after_first=1,
            crop=None, quarter=False):
    if output.suffix.lower() != ".mp4" or output.exists() or output.is_symlink():
        raise ValueError("Choose a new .mp4 output path")
    if end < start or start < max(before_first, after_first):
        raise ValueError("Both inputs must cover the requested inclusive range")
    if before.samefile(after):
        raise ValueError("Select separate before and after renders")
    hashes = [fingerprint(before), fingerprint(after)]
    size, fps, left_count = inspect(before)
    right_size, right_fps, right_count = inspect(after)
    if size != right_size or fps != right_fps:
        raise ValueError("Renders must have matching dimensions and frame rates")
    if end >= min(before_first + left_count, after_first + right_count):
        raise ValueError("Requested last frame missing from at least one render")
    x, y, w, h = crop if crop is not None else (0, 0, *size)
    if (min(x, y) < 0 or min(w, h) <= 0 or x + w > size[0] or y + h > size[1]
            or any(n % 2 for n in (x, y, w, h))):
        raise ValueError("Use an in-bounds rectangle with even pixel coordinates and dimensions")

    count = end - start + 1
    rate = fps / (4 if quarter else 1)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n"]
    filters = []
    for i, (path, first) in enumerate(((before, before_first), (after, after_first))):
        cmd += ["-protocol_whitelist", "file", "-threads", "2", "-i", str(path.resolve())]
        filters.append(f"[{i}:v:0]trim=start_frame={start-first}:end_frame={end-first+1},"
                       f"crop={w}:{h}:{x}:{y},settb=expr={rate.denominator}/{rate.numerator},"
                       f"setpts=N[p{i}]")
    filters.append("[p0][p1]hstack=inputs=2:shortest=1[pair]")
    # Check the decoded output before publishing it. Exclusive create also protects
    # an existing comparison written by another reviewer during encoding.
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        tmp = Path(folder) / "compare.mp4"
        run(cmd + ["-filter_complex", ";".join(filters), "-map", "[pair]", "-an",
                   "-c:v", "libx264", "-threads", "2", "-crf", "15", "-pix_fmt", "yuv420p",
                   "-r", str(rate), "-fps_mode", "cfr", str(tmp)])
        if inspect(tmp) != ((w * 2, h), rate, count):
            raise ValueError("Decoded output does not preserve every requested pair")
        if [fingerprint(before), fingerprint(after)] != hashes:
            raise ValueError("Source changed during comparison")
        result_hash = fingerprint(tmp)
        with tmp.open("rb") as source, output.open("xb") as dest:
            try:
                shutil.copyfileobj(source, dest)
                dest.flush()
            except OSError:
                dest.close()
                output.unlink(missing_ok=True)
                raise
    return {"left": str(before), "right": str(after), "output": str(output),
            "sha256": {"before": hashes[0], "after": hashes[1], "pair": result_hash},
            "speed": "quarter" if quarter else "normal",
            "first_frames": [before_first, after_first], "shot_frames": [start, end],
            "pairs": count, "crop_xywh": [x, y, w, h], "fps": str(rate),
            "scope": "Silent diagnostic only. Check pose, camera match and story in the audience view."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("before", "after", "output"):
        parser.add_argument(key, type=Path)
    for key in ("start", "end"):
        parser.add_argument("--" + key, type=int, required=True, help="Inclusive shot frame")
    for key in ("before-first", "after-first"):
        parser.add_argument("--" + key, type=int, default=1, help="Shot frame at clip start (default 1)")
    parser.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    parser.add_argument("--quarter", action="store_true", help="Play the same pairs at 1/4 speed")
    try:
        print(json.dumps(compare(**vars(parser.parse_args())), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, ZeroDivisionError, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f"compare_motion: {exc}\n")


if __name__ == "__main__":
    main()
