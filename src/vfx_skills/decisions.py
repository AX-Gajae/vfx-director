"""First-reply predictions are independent of geometric checks and production authority."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import re

from .motion import label, require

AXES = ("retain", "change", "request_view")
MODES = {"synthetic", "retrospective", "prospective"}


def timestamp(value):
    dt = datetime.fromisoformat(label(value).replace("Z", "+00:00"))
    require(dt.utcoffset() is not None, "Include the UTC offset in event times")
    return dt


def clean_signals(signals):
    """null = unknown/abstain, [] = explicitly no mention, otherwise scoped directives."""
    require(isinstance(signals, dict) and set(signals) == set(AXES), "Provide all three decision axes")
    result = {}
    for key in AXES:
        items = signals[key]
        if items is None:
            result[key] = None
            continue
        require(isinstance(items, list), "Expected a list or null")
        for item in items:
            require(isinstance(item, list) and len(item) == 4 and all(label(s) for s in item),
                    "Use [actor, property, operation, interval] for each directive")
        require(len(set(map(tuple, items))) == len(items), "Duplicate directive")
        result[key] = sorted(items)
    return result


def validate_prediction(packet, target, sha, recorded):
    if packet is None:
        return None
    fields = {"target", "sha256", "mode", "method", "scope", "lineage", "presented_at",
              "history", "rationale", "alternative", "signals", "audience"}
    require(isinstance(packet, dict) and set(packet) == fields, "Unexpected or missing prediction fields")
    require(packet["target"] == target and packet["sha256"] == sha, "Prediction targets another candidate")
    require(packet["mode"] in MODES, "Specify synthetic, retrospective or prospective mode")
    for key in ("scope", "method", "lineage", "rationale", "alternative"):
        label(packet[key])
    shown = timestamp(packet["presented_at"])
    require(shown <= timestamp(recorded), "Presentation must precede registration")
    require(isinstance(packet["history"], list), "List earlier sources explicitly")
    used = set()
    for item in packet["history"]:
        require(set(item) == {"sha256", "lineage", "replied_at"}, "Invalid precedent")
        previous = item["sha256"]
        require(re.fullmatch("[0-9a-f]{64}", previous) and previous != sha and previous not in used,
                "Duplicate or current media in prior examples")
        require(label(item["lineage"]) != packet["lineage"], "Hold out the current shot family")
        require(timestamp(item["replied_at"]) < shown, "Later or simultaneous feedback in history")
        used.add(previous)
    audience = packet["audience"]
    require(isinstance(audience, dict) and set(audience) == {"integrated_1x", "observation"},
            "Declare audience evidence separately")
    require(type(audience["integrated_1x"]) is bool, "Report whether the integrated cut was seen at 1x")
    label(audience["observation"])
    return {**packet, "signals": clean_signals(packet["signals"])}


def validate_response(row, reply, received):
    prediction = row.get("prediction")
    if prediction is None:
        require("signals" not in reply, "No registered prediction for scoped scoring")
        return {}
    require(reply["scope"] == prediction["scope"], "Feedback must cover the registered scope")
    at = timestamp(reply["replied_at"])
    require(timestamp(prediction["presented_at"]) < at <= timestamp(received), "Invalid reply time")
    if prediction["mode"] == "prospective":
        require(timestamp(row["at"]) < at, "Reply predates registration. No prospective credit.")
    signals = clean_signals(reply["signals"])
    for key, text in (("retain", "keep"), ("change", "change")):
        if signals[key] is not None:
            require(bool(signals[key]) == bool(reply[text]), "Directive labels disagree with feedback text fields")
    return dict(signals=signals, replied_at=reply["replied_at"])


def compare(prediction, decision):
    details = {}
    for axis in AXES:
        pred, actual = prediction["signals"][axis], decision["signals"][axis]
        if actual is None:
            details[axis] = {"status": "unlabeled"}
        elif pred is None:
            details[axis] = {"status": "abstained", "mentioned": bool(actual)}
        else:
            details[axis] = dict(status="scored", expected=bool(pred), mentioned=bool(actual),
                                 exact=actual == pred, hits=sum(x in actual for x in pred),
                                 missed=[x for x in actual if x not in pred],
                                 extra=[x for x in pred if x not in actual])
    complete = all(d["status"] == "scored" for d in details.values())
    return dict(target=decision["target"], axes=details,
                exact=all(d["exact"] for d in details.values()) if complete else None)


def ratio(n, d):
    return round(n / d, 5) if d else None


def summarize(rows):
    """Show each denominator and distinguish no response, missing label and abstention."""
    cases = [compare(p, a) for p, a in rows if a is not None]
    out = {}
    for key in AXES:
        items = [case["axes"][key] for case in cases]
        labeled = [item for item in items if item["status"] != "unlabeled"]
        scored = [item for item in labeled if item["status"] == "scored"]
        tp = sum(d["expected"] and d["mentioned"] for d in scored)
        tn = sum(not d["expected"] and not d["mentioned"] for d in scored)
        positives = sum(d["mentioned"] for d in scored)
        negatives = len(scored)-positives
        hits = sum(d["hits"] for d in scored)
        missed = sum(len(d["missed"]) for d in scored)
        extra = sum(len(d["extra"]) for d in scored)
        out[key] = dict(labeled=len(labeled), unlabeled=len(items)-len(labeled), scored=len(scored),
                        abstained=len(labeled)-len(scored), coverage=ratio(len(scored), len(labeled)),
                        mention_tp=tp, mention_tn=tn, mention_fn=positives-tp, mention_fp=negatives-tn,
                        mention_accuracy=ratio(tp+tn, len(scored)),
                        always_mention_accuracy=ratio(positives, len(scored)),
                        never_mention_accuracy=ratio(negatives, len(scored)),
                        balanced_accuracy=(round((tp/positives+tn/negatives)/2, 5)
                                           if positives and negatives else None),
                        directive_precision=ratio(hits, hits+extra), directive_recall=ratio(hits, hits+missed))
    # Both is a derived fact. Do not threshold a third conflicting alert.
    joint = []
    for case in cases:
        a, b = (case["axes"][key] for key in ("retain", "change"))
        if a["status"] == b["status"] == "scored":
            joint.append((a["expected"] and b["expected"], a["mentioned"] and b["mentioned"]))
    tp = sum(p and y for p, y in joint)
    mixed = dict(scored=len(joint), unscored=len(cases)-len(joint), tp=tp,
                 fn=sum(y and not p for p, y in joint), fp=sum(p and not y for p, y in joint),
                 tn=sum(not p and not y for p, y in joint))
    complete = sum(c["exact"] is not None for c in cases)
    exact = sum(c["exact"] is True for c in cases)
    return dict(registered=len(rows), pending=len(rows)-len(cases), answered=len(cases),
                fully_scored=complete, exact=exact, exact_rate=ratio(exact, complete),
                exact_per_registered=ratio(exact, len(rows)), axes=out, retain_and_change=mixed, cases=cases)


def evaluate(pairs):
    groups = defaultdict(list)
    for row, answer in pairs:
        p = row.get("prediction")
        if p:
            # Never pool a retrospective demo, a live run or a different method.
            groups[(p["mode"], p["method"], p["scope"], p["audience"]["integrated_1x"])].append((p, answer))
    return [dict(mode=k[0], method=k[1], scope=k[2], integrated_1x=k[3], **summarize(v))
            for k, v in sorted(groups.items())]
