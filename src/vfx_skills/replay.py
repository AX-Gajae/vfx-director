"""Append versioned forecasts and later feedback to the existing film_state.json."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .motion import diagnose, label, require
from .runtime import atomic_json, digest, file_hash, read_json

METHOD = "shot-rules-v1"


def now():
    return datetime.now(timezone.utc).isoformat()


def current(state, path):
    target = label(state["current"]["candidate"])
    hits = [a for a in state["artifacts"] if a["id"] == target]
    require(len(hits) == 1, "Expected exactly one matching artifact")
    artifact = hits[0]
    actual = file_hash(path.parent / label(artifact["path"]))
    require(actual == artifact["sha256"], "Candidate changed. Register a new artifact and remeasure.")
    return target, actual


def provenance(notes):
    """Make the method reproducible. Failed attempts carry no positive evidence."""
    refs = notes["references"]
    tools = notes["tools"]
    require(isinstance(refs, list) and isinstance(tools, list) and tools, "List reference and tool records")
    for ref in refs:
        for key in ("id", "source", "locator", "reason"):
            label(ref[key])
        require(ref["origin"] in {"supplied", "search", "local"}, "Unknown reference origin")
        if ref["origin"] == "search":
            label(ref["query"])
            label(ref["tool"])
        require(ref["choice"] in {"use", "reject", "unavailable"}, "Unknown reference choice")
        if ref["choice"] != "unavailable":
            label(ref["observed"])
    require(len({ref["id"] for ref in refs}) == len(refs), "Duplicate reference")
    for tool in tools:
        for key in ("tool", "method", "result"):
            label(tool[key])
        require(tool["status"] in {"success", "failed", "unknown"}, "Unknown tool status")
    require(any(t["status"] == "success" for t in tools), "No successful observation method")
    require(isinstance(notes["preserve"], list), "List the elements to preserve")
    for item in notes["preserve"]:
        label(item)
    return {key: notes[key] for key in ("references", "tools", "preserve")}


def inspect(state, path, notes):
    target, sha = current(state, path)
    require(notes["target"] == target and notes["sha256"] == sha, "Evidence targets another version")
    trace = provenance(notes)
    require(not set(notes).intersection({"reply", "feedback", "decisions", "actual"}),
            "Remove later feedback from the observation packet")
    result = diagnose(notes["tracks"])
    return dict(target=target, sha256=sha, method=METHOD, trace=trace, **result)


@contextmanager
def edit(path, revision):
    """Serialize cooperating local writers. Keep the original if any check fails."""
    path = path.resolve(strict=True)
    lock = path.with_name(path.name + ".lock")
    with lock.open("x", encoding="utf-8") as stream:
        stream.write(now())
    try:
        before = file_hash(path)
        state = read_json(path)
        require(type(state["revision"]) is int and state["revision"] == revision, "Stale revision. Reload state.")
        require(state["schema_version"] == 1, "Unsupported film state version")
        yield state
        require(file_hash(path) == before, "Concurrent state change. Reload state.")
        state.update(revision=revision+1, updated_at=now())
        atomic_json(path, state)
    finally:
        lock.unlink()


def freeze(state, path, notes):
    report = inspect(state, path, notes)
    target, sha = report["target"], report["sha256"]
    for row in state["checks"]:
        if row.get("method") == METHOD:
            require(sha != row["sha256"] and target not in row["targets"], "Already forecast. Use a new version.")
    for decision in state["decisions"]:
        require(target != decision.get("target") and target not in decision.get("targets", [])
                and sha != decision.get("sha256"), "This candidate already has feedback")
    # Never mutate old observations. A new artifact needs its own check.
    for row in state["checks"]:
        if row.get("method") == METHOD and row.get("currency") == "current":
            row["currency"] = "stale"
    verdict = {"revise": "failed", "keep": "verified_for_scope", "inspect": "unverified"}
    check_id = "forecast-" + sha[:16]
    require(not any(c.get("id") == check_id for c in state["checks"]), "Check ID collision")
    row = dict(id=check_id, category="causal_contact", targets=[target],
               coverage="Sampled geometric thresholds and stated event order only. No force, acting or final sign-off.",
               currency="current", verdict=verdict[report["forecast"]["action"]],
               at=now(), input_digest=digest(notes), **report)
    row["seal"] = seal(row)
    state["checks"].append(row)
    state.update(stage="feedback", next_action={"agent": "vfx_editor", "check": row["id"],
                                               "task": "Compare only when actual feedback is available."})
    return row


def seal(row):
    return digest({k: v for k, v in row.items() if k not in {"seal", "currency"}})


def actual(state, path, reply):
    target, sha = current(state, path)
    rows = [r for r in state["checks"] if r.get("method") == METHOD and r["targets"] == [target]
            and r["currency"] == "current" and r["sha256"] == sha]
    require(len(rows) == 1, "Freeze a current forecast first")
    row = rows[0]
    require(row["seal"] == seal(row), "Forecast has changed")
    require(reply["target"] == target and reply["sha256"] == sha, "Feedback targets another version")
    require(not any(d.get("check") == row["id"] for d in state["decisions"]), "Already compared")
    for key in ("source", "scope", "rationale"):
        label(reply[key])
    require(reply["action"] in {"keep", "revise", "inspect"}, "Unknown feedback action")
    for key in ("keep", "change"):
        require(isinstance(reply[key], list), "List the scoped feedback")
        for item in reply[key]:
            label(item)
    require(reply["action"] != "revise" or reply["change"], "Name the requested change")
    require(reply["action"] != "keep" or not reply["change"], "Record partial changes as revise")
    cues = reply["cues"]
    require(isinstance(cues, list), "Expected a list of actor/site/issue cues")
    for cue in cues:
        require(isinstance(cue, list) and len(cue) == 3 and all(label(i) for i in cue),
                "Expected [actor, site, issue]")
    require(len(set(map(tuple, cues))) == len(cues), "Duplicate feedback cues")
    decision = {key: reply[key] for key in
                ("target", "sha256", "source", "scope", "rationale", "action", "keep", "change")}
    decision.update(check=row["id"], forecast_seal=row["seal"], cues=sorted(cues), at=now())
    state["decisions"].append(decision)
    revise = decision["action"] == "revise"
    state.update(stage="plan" if revise else "review",
                 next_action={"agent": "vfx_director" if revise else "vfx_reviewer",
                              "keep": decision["keep"], "change": decision["change"],
                              "task": "Scope the repair and retest" if revise
                              else "Reconcile uncovered checks with the brief"})
    return decision


def score(state):
    results = []
    checks = [r for r in state["checks"] if r.get("method") == METHOD]
    for row in checks:
        require(row["seal"] == seal(row), "Invalid forecast seal")
        answers = [d for d in state["decisions"] if d.get("check") == row["id"]]
        if not answers:
            continue
        require(len(answers) == 1 and answers[0]["forecast_seal"] == row["seal"]
                and answers[0]["sha256"] == row["sha256"] and answers[0]["target"] == row["target"],
                "Feedback does not match frozen forecast")
        answer = answers[0]
        predicted = row["forecast"]
        matches = answer["action"] == predicted["action"]
        results.append(dict(target=row["target"], forecast=predicted["action"], actual=answer["action"],
                            action_match=matches, action_and_cues_match=matches and predicted["cues"] == answer["cues"],
                            missed=[c for c in answer["cues"] if c not in predicted["cues"]],
                            extra=[c for c in predicted["cues"] if c not in answer["cues"]]))
    return dict(method=METHOD, compared=len(results), pending=len(checks)-len(results),
                action_matches=sum(r["action_match"] for r in results),
                action_and_cues_matches=sum(r["action_and_cues_match"] for r in results), results=results)


def add_commands(commands):
    sub = commands.add_parser("review", help="Local measured shot review").add_subparsers(dest="action", required=True)
    for name in ("inspect", "forecast", "feedback", "score"):
        p = sub.add_parser(name)
        p.add_argument("state", type=Path)
        if name != "score":
            p.add_argument("input", type=Path, help="Observation JSON or later feedback JSON")
        if name in ("forecast", "feedback"):
            p.add_argument("--revision", type=int, required=True)


def run(args):
    try:
        if args.action == "score":
            return score(read_json(args.state))
        data = read_json(args.input)
        if args.action == "inspect":
            return inspect(read_json(args.state), args.state.resolve(), data)
        with edit(args.state, args.revision) as state:
            action = freeze if args.action == "forecast" else actual
            result = action(state, args.state.resolve(), data)
            return dict(revision=args.revision + 1, record=result, next_action=state["next_action"])
    except (TypeError, AttributeError, OverflowError) as exc:
        raise ValueError(f"Invalid review data: {exc}") from exc
