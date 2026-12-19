"""Flask API behind the dashboard: configure a run, drive it, and observe it.

    python -m backend.app
"""
import json
import logging
import os
import threading
import time

from flask import Flask, jsonify, request
from flask_cors import CORS

from backend import history, monitor
from backend.progress import RunProgress
from backend.runner import ScriptRunner
from swarmvision import settings
from swarmvision.aggregation import STRATEGIES

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

PORT = int(os.environ.get("SWARMVISION_API_PORT", 5003))
FRONTEND_BUILD = settings.PROJECT_ROOT / "frontend" / "build"

app = Flask(__name__, static_folder=str(FRONTEND_BUILD), static_url_path="/")
CORS(app, resources={r"/api/*": {"origins": "http://localhost:3000"}})

progress = RunProgress()
chain_view = monitor.ChainView()
# The run shown live: its archive id and the configuration it was started with.
current_run = {"id": None, "config": None}
archive_lock = threading.Lock()


def archive_when_quiet():
    """Save the current run to the archive once its processes have stopped."""

    def work():
        deadline = time.time() + 30
        while any(runner.running for runner in runners.values()) and time.time() < deadline:
            time.sleep(0.5)
        archive_current_run()

    threading.Thread(target=work, daemon=True).start()


runners = {
    "setup": ScriptRunner("setup"),
    "collaborator": ScriptRunner("collaborator", on_line=progress.on_collaborator_line),
    "manager": ScriptRunner("manager", on_line=progress.on_manager_line, on_exit=archive_when_quiet),
}


def run_stage():
    """Where the current run stands, as one word."""
    setup, collaborator, manager = (runners[n] for n in ("setup", "collaborator", "manager"))
    if manager.status == "running":
        return "training"
    if manager.status in ("completed", "failed", "stopped"):
        return manager.status
    if collaborator.status == "running":
        return "hospitals_joined"
    if collaborator.status in ("failed", "stopped"):
        return collaborator.status
    if setup.status == "running":
        return "initialising"
    if setup.status == "completed":
        return "ready"
    if setup.status == "failed":
        return "failed"
    return "idle"


def refuse(message, code=409):
    return jsonify({"status": "error", "message": message}), code


def services_down():
    missing = []
    if not monitor.check_chain()["ok"]:
        missing.append("the local chain (run `make chain`)")
    if not monitor.check_ipfs()["ok"]:
        missing.append("IPFS (run `make ipfs`)")
    return " and ".join(missing)


@app.route("/")
def index():
    return app.send_static_file("index.html")


def current_simulation():
    return monitor.read_simulation() if runners["setup"].status == "completed" else None


def read_reports():
    if not settings.ROUND_REPORTS_PATH.exists():
        return []
    try:
        with open(settings.ROUND_REPORTS_PATH) as f:
            return json.load(f)
    except json.JSONDecodeError:  # the file is being written
        return []


def build_state():
    simulation = current_simulation()
    manager = runners["manager"]
    defaults = {"phase": progress.default_phase, "round": 0, "epoch": 0, "epochs": 0, "metrics": None}
    hospitals = [
        {**hospital, **defaults, **progress.hospitals.get(hospital["name"], {})}
        for hospital in (simulation or {}).get("hospitals", [])
    ]
    config = settings.read_run_config()
    run_config = current_run["config"] or config
    end = manager.finished_at or time.time()
    return {
        "run_id": current_run["id"],
        "stage": run_stage(),
        "config": config,
        "run_config": run_config,
        "strategies": sorted(STRATEGIES),
        "dataset_limit": settings.DATASET_LIMIT,
        "services": {"chain": monitor.check_chain(), "ipfs": monitor.check_ipfs()},
        "contract": {
            "address": simulation["contract"]["address"] if simulation else None,
            "state": chain_view.state(simulation),
        },
        "processes": {name: runner.summary() for name, runner in runners.items()},
        "run": {
            "current_round": progress.current_round,
            "completed_rounds": progress.completed_rounds,
            "total_rounds": int(run_config["rounds"]),
            "manager_phase": progress.manager_phase,
            "elapsed_seconds": (end - manager.started_at) if manager.started_at else None,
        },
        "hospitals": hospitals,
    }


def archive_current_run():
    """Write the current run to `runs/<id>/`. Does nothing before the first run."""
    with archive_lock:
        if not current_run["id"]:
            return
        try:
            audit = chain_view.audit_trail(current_simulation())
        except Exception:
            audit = []
        history.save(
            current_run["id"],
            build_state(),
            {name: list(runner.logs) for name, runner in runners.items()},
            read_reports(),
            audit,
        )
        logger.info("Run %s archived", current_run["id"])


@app.route("/api/state")
def state():
    return jsonify(build_state())


@app.route("/api/configure", methods=["POST"])
def configure():
    if run_stage() in ("initialising", "hospitals_joined", "training"):
        return refuse("The configuration cannot change while a run is in progress.")
    body = request.json or {}
    try:
        rounds, epochs = int(body["rounds"]), int(body["epochs"])
    except (KeyError, TypeError, ValueError):
        return refuse("Rounds and epochs must be whole numbers.", 400)
    aggregation = body.get("aggregation", settings.read_run_config()["aggregation"])
    if rounds < 1 or epochs < 1:
        return refuse("Rounds and epochs must be at least 1.", 400)
    if aggregation not in STRATEGIES:
        return refuse(f"Unknown aggregation strategy '{aggregation}'.", 400)
    saved = settings.write_run_config({"rounds": rounds, "epochs": epochs, "aggregation": aggregation})
    return jsonify({"status": "success", "config": saved})


@app.route("/api/setup", methods=["POST"])
def start_setup():
    """Deploy a fresh contract and register the hospitals."""
    # After training ends the hospitals take a moment to print their summary and exit.
    deadline = time.time() + 15
    while runners["collaborator"].running and not runners["manager"].running and time.time() < deadline:
        if runners["manager"].status == "idle":
            break  # hospitals are waiting for a manager that was never started
        time.sleep(0.5)
    if runners["manager"].status != "running":
        runners["collaborator"].stop()
    if any(runner.running for runner in runners.values()):
        return refuse("Stop the current run before initialising a new one.")
    down = services_down()
    if down:
        return refuse(f"Cannot reach {down}.")
    archive_current_run()  # keep the previous run before wiping the live view
    for runner in runners.values():
        runner.reset()
    progress.reset()
    current_run.update(id=history.new_run_id(), config=settings.read_run_config())
    if settings.ROUND_REPORTS_PATH.exists():
        settings.ROUND_REPORTS_PATH.unlink()
    runners["setup"].start()
    return jsonify({"status": "success"})


@app.route("/api/hospitals/join", methods=["POST"])
def hospitals_join():
    if run_stage() != "ready":
        return refuse("Initialise the network first.")
    runners["collaborator"].start()
    return jsonify({"status": "success"})


@app.route("/api/training/start", methods=["POST"])
def start_training():
    if run_stage() != "hospitals_joined":
        return refuse("The hospitals must join before training starts.")
    runners["manager"].start()
    return jsonify({"status": "success"})


@app.route("/api/stop", methods=["POST"])
def stop():
    stopped = [name for name in ("manager", "collaborator", "setup") if runners[name].stop()]
    if not stopped:
        return refuse("Nothing is running.")
    archive_when_quiet()
    return jsonify({"status": "success", "stopped": stopped})


@app.route("/api/logs")
def logs():
    source = request.args.get("source", "manager")
    if source not in runners:
        return refuse("Unknown log source.", 400)
    after = int(request.args.get("after", 0))
    lines = runners[source].logs
    return jsonify({"lines": lines[after:], "next": len(lines), "started_at": runners[source].started_at})


@app.route("/api/reports")
def reports():
    return jsonify({"reports": read_reports()})


@app.route("/api/audit")
def audit():
    try:
        return jsonify({"entries": chain_view.audit_trail(current_simulation())})
    except Exception as error:
        logger.warning("Audit trail unavailable: %s", error)
        return jsonify({"entries": [], "error": "The chain is not reachable."})


# ------------------------------------------------------------ run history


@app.route("/api/runs")
def list_runs():
    return jsonify({"runs": history.list_runs(request.args.get("q", ""))})


@app.route("/api/runs/<run_id>")
def get_run(run_id):
    try:
        run = history.load(run_id)
    except ValueError:
        return refuse("Invalid run id.", 400)
    if not run:
        return refuse("Run not found.", 404)
    return jsonify(run)


@app.route("/api/runs/<run_id>/logs")
def get_run_logs(run_id):
    try:
        lines = history.load_logs(run_id, request.args.get("source", "manager"))
    except ValueError as error:
        return refuse(str(error), 400)
    after = int(request.args.get("after", 0))
    return jsonify({"lines": lines[after:], "next": len(lines), "started_at": run_id})


@app.route("/api/runs/<run_id>/audit")
def get_run_audit(run_id):
    try:
        run = history.load(run_id)
    except ValueError:
        return refuse("Invalid run id.", 400)
    return jsonify({"entries": run["audit"] if run else []})


if __name__ == "__main__":
    logger.info("Starting Flask server on port %s", PORT)
    app.run(host="127.0.0.1", port=PORT, threaded=True)
