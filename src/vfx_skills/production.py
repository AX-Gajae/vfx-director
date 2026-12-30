"""Read-only selection of unfinished deliverables from a single film state."""
from __future__ import annotations

from pathlib import Path

from .runtime import file_hash, read_json, root


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Use non-empty output, stage and check IDs")
    return value


def _index(rows):
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected a record with an ID")
        key = _text(row.get("id"))
        if key in result:
            raise ValueError(f"Ambiguous record ID: {key}")
        result[key] = row
    return result


def _check(row, target, sha):
    # A decision replay, including its scoped geometry verdict, is not a delivery receipt.
    if not row or "rule_baseline" in row or "forecast" in row:
        return "missing"
    if (row.get("currency") != "current" or row.get("sha256") != sha
            or not isinstance(row.get("targets"), list) or target not in row["targets"]):
        return "stale"
    if row.get("verdict") == "failed":
        return "failed"
    if row.get("verdict") != "verified_for_scope" or not row.get("evidence") or not row.get("coverage"):
        return "unverified"
    return "verified"


def next_work(backend, state, folder: Path):
    """Respect brief order. Never schedule forecast collection, generation or publication."""
    outputs = state.get("brief", {}).get("outputs")
    if outputs is None:
        stage = state.get("stage")
        # Old replay sessions could leave otherwise actionable work parked at feedback.
        if stage == "feedback":
            stage = "review" if state.get("current", {}).get("candidate") else "plan"
        return stage, None
    if not isinstance(outputs, list) or not outputs:
        raise ValueError("brief.outputs must list at least one requested result")
    stages = read_json(root() / "config/workflow.json")["routes"][backend]
    artifacts = _index(state["artifacts"])
    checks = _index(state["checks"])
    work, ready = [], []
    for target, item in _index(outputs).items():
        stage = _text(item.get("stage"))
        if stage not in stages or stage == "feedback":
            raise ValueError(f"Unsupported production stage: {backend}/{stage}")
        required = item.get("checks")
        if not isinstance(required, list) or not required:
            raise ValueError(f"Name the required acceptance check(s) for {target}")
        artifact = artifacts.get(target)
        path = folder / _text(artifact.get("path")) if artifact else None
        job = {"id": target, "stage": stage}
        if path is None:
            job.update(reason="not_created")
        elif not path.is_file() or path.stat().st_size == 0:
            job.update(reason="recover_or_recreate", path=str(path))
        elif not artifact.get("sha256") or file_hash(path) != artifact["sha256"]:
            job.update(reason="reconcile_version", stage="review", path=str(path))
        else:
            statuses = {key: _check(checks.get(key), target, artifact["sha256"])
                        for key in map(_text, required)}
            outstanding = {k: v for k, v in statuses.items() if v != "verified"}
            if not outstanding:
                ready.append({"id": target, "path": str(path), "checks": required})
                continue
            job.update(stage="review", reason="resolve_checks", path=str(path),
                       outstanding=outstanding, reuse=[k for k in statuses if k not in outstanding])
        work.append(job)
    if state.get("open_issues"):
        work.append(dict(stage="review", reason="resolve_open_issues", issues=state["open_issues"]))
    focus = work[0] if work else None
    return (focus["stage"] if focus else "deliver"), {
        "requested": len(outputs), "verified": ready, "remaining": work, "focus": focus,
        "ready_for_handoff": not work,
    }
