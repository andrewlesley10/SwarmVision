"""Archive of finished runs: one folder per run under `runs/`, named by start time."""
import json
import re
import time

from swarmvision import settings

RUN_ID = re.compile(r"^\d{8}-\d{6}$")
LOG_SOURCE = re.compile(r"^[A-Za-z-]+$")


def new_run_id():
    return time.strftime("%Y%m%d-%H%M%S")


def _run_dir(run_id):
    if not RUN_ID.match(run_id or ""):
        raise ValueError("Invalid run id")
    return settings.RUNS_DIR / run_id


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def _read(path, default):
    if not path.exists():
        return default
    with open(path) as f:
        return json.load(f)


def summarise(run_id, state, reports):
    """The line shown for a run in the history list."""
    final = reports[-1]["metrics"] if reports else {}
    processes = state["processes"]
    started = processes["setup"]["started_at"]
    finished = max((p["finished_at"] or 0) for p in processes.values()) or None
    return {
        "id": run_id,
        "started_at": started,
        "finished_at": finished,
        "status": state["stage"],
        "config": state["run_config"],
        "mode": state["run_config"].get("mode", "manager"),
        "dataset_limit": state["dataset_limit"],
        "contract": state["contract"]["address"],
        "rounds_completed": state["run"]["completed_rounds"],
        "total_rounds": state["run"]["total_rounds"],
        "accuracy": final.get("accuracy"),
        "auc": final.get("auc"),
        "loss": final.get("loss"),
    }


def save(run_id, state, logs, reports, audit):
    """Write everything about one run. Safe to call again for the same run."""
    folder = _run_dir(run_id)
    _write(folder / "run.json", summarise(run_id, state, reports))
    _write(folder / "state.json", state)
    _write(folder / "rounds.json", reports)
    _write(folder / "audit.json", audit)
    for source, lines in logs.items():
        _write(folder / "logs" / f"{source}.json", lines)


def list_runs(query=""):
    """Summaries of all saved runs, newest first, filtered by a search text."""
    if not settings.RUNS_DIR.exists():
        return []
    needle = query.strip().lower()
    runs = []
    for folder in sorted(settings.RUNS_DIR.iterdir(), reverse=True):
        if not RUN_ID.match(folder.name):
            continue
        summary = _read(folder / "run.json", None)
        if not summary:
            continue
        started = summary.get("started_at")
        searchable = " ".join(
            [
                summary["id"],
                summary["status"],
                summary["config"]["aggregation"],
                summary.get("mode", "manager"),
                time.strftime("%Y-%m-%d %H:%M %d %B %Y %A", time.localtime(started)) if started else "",
            ]
        ).lower()
        if not needle or all(word in searchable for word in needle.split()):
            runs.append(summary)
    return runs


def load(run_id):
    folder = _run_dir(run_id)
    if not (folder / "run.json").exists():
        return None
    return {
        "summary": _read(folder / "run.json", {}),
        "state": _read(folder / "state.json", {}),
        "reports": _read(folder / "rounds.json", []),
        "audit": _read(folder / "audit.json", []),
    }


def load_logs(run_id, source):
    if not LOG_SOURCE.match(source or ""):
        raise ValueError("Unknown log source")
    return _read(_run_dir(run_id) / "logs" / f"{source}.json", [])
