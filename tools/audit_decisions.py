"""Read an existing local Doppel study74 export. Print aggregate metrics only."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vfx_skills.motion import require
from vfx_skills.runtime import file_hash, read_json

AXES = ("retain", "change", "both")


def checked(path):
    packet = read_json(path)
    raw = json.dumps(packet["data"], sort_keys=True, ensure_ascii=False, allow_nan=False)
    require(sha256(raw.encode()).hexdigest() == packet["seal"], "Modified study packet")
    return packet["data"]


def ratio(n, d):
    return round(n / d, 5) if d else None


def metrics(actual, scores, threshold):
    flags = [p >= threshold for p in scores]
    tp = sum(y and f for y, f in zip(actual, flags, strict=True))
    tn = sum(not y and not f for y, f in zip(actual, flags))
    pos, neg = sum(actual), len(actual)-sum(actual)
    # Ties share a precision value. No preferred order for equally ranked cases.
    groups = Counter(scores)
    hits = Counter(p for y, p in zip(actual, scores) if y)
    found = seen = 0
    area = 0.
    for p in sorted(groups, reverse=True):
        seen += groups[p]
        found += hits[p]
        area += hits[p]*found/seen
    return dict(n=len(actual), positives=pos, flagged=sum(flags), tp=tp, fp=neg-tn, fn=pos-tp, tn=tn,
                precision=ratio(tp, sum(flags)), recall=ratio(tp, pos), accuracy=ratio(tp+tn, len(actual)),
                balanced_accuracy=round((tp/pos+tn/neg)/2, 5) if pos and neg else None,
                always_positive_accuracy=ratio(pos, len(actual)), base_rate=ratio(pos, len(actual)),
                average_precision=ratio(area, pos),
                brier=ratio(sum((y-p)**2 for y, p in zip(actual, scores)), len(actual)))


def summarize(rows, picks):
    result = dict(n=len(rows), revised_labels=sum(r["changed"] for r in rows))
    for source in ("rolling", "fixed"):
        scores = [r[source] for r in rows]
        output = {name: metrics([r["truth"][i] for r in rows], [p[i] for p in scores], picks[i]["limit"])
                  for i, name in enumerate(AXES)}
        # Three independently thresholded alerts need not form a coherent action.
        votes = [tuple(v >= k["limit"] for v, k in zip(p, picks)) for p in scores]
        output["conflicting_alerts"] = sum((k and c) != b for k, c, b in votes)
        result[source] = output
    result["always_change_only_exact"] = ratio(sum(r["truth"] == (False, True, False) for r in rows), len(rows))
    return result


def probabilities(item, picks):
    a, b, j = [item["methods"][pick["method"]][i] for i, pick in enumerate(picks)]
    require(all(0 <= x <= 1 for x in (a, b, j)), "Invalid score")
    return (a, b, round(max(0, a+b-1, min(a, b, j)), 7))


def audit(folder):
    study = folder / "study74"
    design = checked(study / "design.json")
    picks = design["picks"]
    require(len(picks) == 3 and all(0 <= p["limit"] <= 1 for p in picks), "Bad design")
    banks = {}
    stamps = {}
    for name, filename in (("rolling", "next.json"), ("fixed", "frozen.json")):
        data = checked(study / filename)
        require(data["design"] == file_hash(study / "design.json"), "Different design")
        banks[name] = {p["i"]: p for p in data["pred"]}
        require(len(data["pred"]) == len(banks[name]), "Duplicate prediction")
        stamps[name] = data["at"]
    require(banks["rolling"].keys() == banks["fixed"].keys(), "Different forecast cohorts")
    seen, ids, rows = set(), set(), []
    with (folder / "Decisions74.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            ident = int(row["기록"])
            require(ident not in ids, "Duplicate outcome")
            ids.add(ident)
            at, reply = float(row["전달"]), float(row["실제 답변 시각"])
            media = row["영상 SHA256"].split("|")
            require(not seen.intersection(media) and len(set(media)) == len(media), "Repeated media")
            seen.update(media)
            labels = [row[key] for key in ("유지 관찰", "변경 재검토", "동시 관찰", "이전 수정 분류")]
            require(all(v in {"0", "1"} for v in labels), "Missing or ambiguous label")
            keep, change, both, old = [v == "1" for v in labels]
            require((keep and change) == both and math.isfinite(reply), "Inconsistent outcome")
            entry = dict(project=row["작품"], truth=(keep, change, both), changed=old != change, reply=reply)
            for key, bank in banks.items():
                p = bank[ident]
                require(p["project"] == entry["project"] and p["at"] == at and p["sha"] == media
                        and p["cutoff"] < at < reply and ident not in {v["i"] for v in p["examples"]},
                        "Prediction identity or cutoff mismatch")
                entry[key] = probabilities(p, picks)
            require(float(row["최종 학습 시각"]) == banks["rolling"][ident]["cutoff"]
                    and entry["rolling"] == tuple(float(row[k]) for k in
                                                  ("사전 고정 유지", "사전 고정 변경", "사전 고정 동시")),
                    "Different prediction in CSV")
            rows.append(entry)
    require(rows, "No cases")
    by_project = {key: summarize([r for r in rows if r["project"] == key], picks)
                  for key in sorted({r["project"] for r in rows})}
    return dict(mode="retrospective", alerts_only=True, exported=len(banks["rolling"]),
                unscored=len(banks["rolling"])-len(rows), unique_media=len(seen),
                packets_saved_after_reply={k: sum(t >= r["reply"] for r in rows) for k, t in stamps.items()},
                thresholds=[p["limit"] for p in picks], overall=summarize(rows, picks), projects=by_project)


def audit_turns(path):
    """An older six-intent conversation test. Do not merge with shot decisions."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    counts = Counter(row["actual"] for row in rows)
    require(rows and set(counts).issubset(set("ARVCSO")), "Unknown conversation intent")
    require(len({r["id"] for r in rows}) == len(rows), "Repeated conversation ID")
    results = {}
    for name in ("baseline", "text", "visual", "scene", "stage", "stage_media", "blend"):
        hits = Counter(r["actual"] for r in rows if r[name] == r["actual"])
        results[name] = dict(correct=sum(hits.values()), accuracy=ratio(sum(hits.values()), len(rows)),
                             macro_recall=ratio(sum(hits[k]/n for k, n in counts.items()), len(counts)))
    return dict(cases=len(rows), actual=counts, strict=dict(Counter(r["strict"] or "unlabeled" for r in rows)),
                methods=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--turns", type=Path, help="Optional, separate Replay.csv six-intent benchmark")
    try:
        args = parser.parse_args()
        report = audit(args.folder)
        if args.turns:
            report["conversation"] = audit_turns(args.turns)
        print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    except (KeyError, ValueError, OSError, TypeError, IndexError) as exc:
        parser.exit(2, f"Audit failed: {exc}\n")
