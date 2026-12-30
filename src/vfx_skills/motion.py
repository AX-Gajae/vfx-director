"""Small, reviewable tests over supplied observations. No automatic pose extraction."""
from __future__ import annotations

from math import acos, degrees, dist, hypot, isfinite


def require(test, message):
    if not test:
        raise ValueError(message)


def label(value):
    require(isinstance(value, str) and value.strip(), "Expected a non-empty label")
    return value


def number(value):
    require(type(value) in (int, float) and isfinite(value), "Expected a finite measurement")
    return value


def vector(value):
    require(isinstance(value, list) and len(value) == 3, "Expected three coordinates")
    return [number(v) for v in value]


def angle(a, b):
    u, v = hypot(*a), hypot(*b)
    if not u or not v:
        return None
    cosine = sum((x/u)*(y/v) for x, y in zip(a, b))
    return degrees(acos(max(-1, min(1, cosine))))


def segments(row):
    e, w, p = (vector(row[key]) for key in ("elbow", "wrist", "palm"))
    return [y-x for x, y in zip(e, w)], [y-x for x, y in zip(w, p)]


def analyze(track):
    """Inspect one contiguous shot, actor and contact site. Never bridge a cut or gap."""
    actor, site = label(track["actor"]), label(track["site"])
    mode, space = track["mode"], track["space"]
    require((mode, space) in {("plant", "support_local_mm"), ("wrist", "world_mm"),
                              ("plant", "screen_px"), ("wrist", "screen_px")},
            "Use support-local plant or world-space wrist measurements")
    limit = number(track["limit"])
    require(limit > 0 and (mode != "wrist" or limit < 180), "Invalid shot-specific limit")
    rows = track["frames"]
    require(isinstance(rows, list) and len(rows) >= 2, "At least two frames required")
    indices = [row["frame"] for row in rows]
    require(all(type(i) is int and i >= 0 for i in indices) and indices == sorted(set(indices)),
            "Unique frame numbers in chronological order required")
    issues, gaps, measurements = [], [], []
    prior = anchor = None
    for i, row in enumerate(rows):
        frame = row["frame"]
        if i and frame != indices[i-1] + 1:
            gaps.append([indices[i-1]+1, frame-1, "unsampled"])
            prior = anchor = None
        if row.get("visible") is not True or space == "screen_px":
            gaps.append([frame, frame, "projection" if space == "screen_px" else "visibility"])
            prior = anchor = None
            continue
        if mode == "plant":
            if row.get("planted") is not True:
                if row.get("planted") is not False:
                    gaps.append([frame, frame, "unknown support"])
                anchor = None
                continue
            point = vector(row["point"])
            if anchor is None:
                anchor = frame, point
                continue
            delta = dist(point, anchor[1])
            sample = dict(start=anchor[0], end=frame, drift_mm=round(delta, 4))
            measurements.append(sample)
            if delta > limit:
                issues.append(dict(code="support_drift", **sample))
        else:
            a, b = segments(row)
            bend = angle(a, b)
            if bend is None:
                gaps.append([frame, frame, "degenerate segment"])
                prior = None
                continue
            sample = dict(frame=frame, bend_deg=round(bend, 3))
            if prior:
                # Change only one segment direction at a time. This isolates a
                # geometric contribution, not a rig cause or a clinical limit.
                old_a, old_b = prior
                sample.update(hold_forearm_deg=round(angle(old_a, b), 3),
                              hold_palm_deg=round(angle(a, old_b), 3))
            measurements.append(sample)
            if bend > limit:
                issues.append(dict(code="wrist_bend", **sample))
            prior = a, b

    order = track.get("order")
    if order is not None:
        before, after = label(order["before"]), label(order["after"])
        require(before != after, "Expected two distinct events")
        x, y = order.get("before_frame"), order.get("after_frame")
        if any(type(t) is not int or t not in indices for t in (x, y)):
            gaps.append([indices[0], indices[-1], "missing event evidence"])
        elif any(start <= max(x, y) and end >= min(x, y) for start, end, _ in gaps):
            gaps.append([min(x, y), max(x, y), "event interval incomplete"])
        elif x >= y:
            issues.append(dict(code="event_order", expected_first=before, first_frame=x,
                               expected_second=after, second_frame=y))
    if not measurements:
        gaps.append([indices[0], indices[-1], "no usable measurement"])
    return dict(actor=actor, site=site, space=space, frames=[indices[0], indices[-1]],
                mode=mode, limit=limit, order=order, measurements=measurements, issues=issues, gaps=gaps)


RETEST = {
    "support_drift": "Inspect the planted point relative to its support through weight transfer. Check contact surfaces before changing foot keys.",
    "wrist_bend": "Check elbow and palm directions independently, then replay grip, clearance and the adjacent poses.",
    "event_order": "Review both onset frames and restore the specified trigger before the response.",
}


def diagnose(tracks):
    require(isinstance(tracks, list) and tracks, "At least one measured track required")
    findings = [analyze(track) for track in tracks]
    require(len({(f["actor"], f["site"]) for f in findings}) == len(findings),
            "Use one track per actor and site in a shot")
    cues = sorted({(f["actor"], f["site"], issue["code"])
                   for f in findings for issue in f["issues"]})
    incomplete = any(f["gaps"] for f in findings)
    action = "revise" if cues else "inspect" if incomplete else "keep"
    return {
        "evidence": findings,
        "incomplete": incomplete,
        "rule_baseline": {"action": action, "cues": [list(cue) for cue in cues]},
        "retest": [RETEST[code] for code in sorted({c[2] for c in cues})]
                  + (["Collect missing views or evaluated geometry."] if incomplete else []),
    }
