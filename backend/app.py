"""Flask API behind the dashboard: configure a run, drive it, and observe it.

    python -m backend.app
"""
import json
import logging
import os
import shutil
import threading
import time
from functools import partial

from flask import Flask, jsonify, request
from flask_cors import CORS

from backend import history, monitor
from backend.progress import RunProgress, SwarmProgress
from backend.runner import ScriptRunner
from swarmvision import settings
from swarmvision.aggregation import STRATEGIES
from swarmvision.evaluation import combine_node_reports

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

PORT = int(os.environ.get("SWARMVISION_API_PORT", 5003))
FRONTEND_BUILD = settings.PROJECT_ROOT / "frontend" / "build"

app = Flask(__name__, static_folder=str(FRONTEND_BUILD), static_url_path="/")
CORS(app, resources={r"/api/*": {"origins": "http://localhost:3000"}})

progress = RunProgress()
swarm_progress = SwarmProgress()
NODE_NAMES = list(settings.HOSPITAL_SPLIT)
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


def node_key(name):
    return f"node-{name}"


def node_exited():
    """Swarm mode: archive the run when the last node has stopped."""
    if not any(runner.running for runner in node_runners()):
        archive_current_run()


runners = {
    "setup": ScriptRunner("setup"),
    "collaborator": ScriptRunner("collaborator", on_line=progress.on_collaborator_line),
    "manager": ScriptRunner("manager", on_line=progress.on_manager_line, on_exit=archive_when_quiet),
    # Swarm mode: one process per hospital and no manager.
    **{
        node_key(name): ScriptRunner(
            node_key(name),
            module="node",
            args=(name,),
            on_line=partial(swarm_progress.on_node_line, name),
            on_exit=node_exited,
        )
        for name in NODE_NAMES
    },
}


def node_runners():
    return [runners[node_key(name)] for name in NODE_NAMES]


def active_mode():
    """Mode of the run being shown: fixed when the network is initialised."""
    return (current_run["config"] or settings.read_run_config()).get("mode", "manager")


def setup_stage():
    return {"running": "initialising", "completed": "ready", "failed": "failed"}.get(
        runners["setup"].status, "idle"
    )


def swarm_stage():
    nodes = node_runners()
    if any(node.running for node in nodes):
        return "training"
    if all(node.status == "idle" for node in nodes):
        return setup_stage()
    if swarm_progress.finished:
        return "completed"
    return "failed" if any(node.status == "failed" for node in nodes) else "stopped"


def run_stage():
    """Where the current run stands, as one word."""
    if active_mode() == "swarm":
        return swarm_stage()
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


def read_json(path, default):
    if not path.exists():
        return default
    try:
        with open(path) as f:
            return json.load(f)
    except json.JSONDecodeError:  # the file is being written
        return default


def read_reports():
    if active_mode() == "swarm":
        # Each hospital scores the agreed model on its own data; add their reports up.
        by_node = {name: read_json(settings.NODE_REPORTS_DIR / f"{name}.json", []) for name in NODE_NAMES}
        return combine_node_reports({name: reports for name, reports in by_node.items() if reports})
    return read_json(settings.ROUND_REPORTS_PATH, [])


def swarm_hospital(hospital):
    """One hospital's card in swarm mode: its node's progress and process status."""
    defaults = {"phase": swarm_progress.default_phase, "round": 0, "epoch": 0, "epochs": 0, "metrics": None}
    entry = {**hospital, **defaults, **swarm_progress.hospitals.get(hospital["name"], {})}
    entry["process"] = runners[node_key(hospital["name"])].status
    if entry["process"] in ("stopped", "failed"):
        entry["phase"] = "offline"
    return entry


def swarm_elapsed():
    nodes = [node for node in node_runners() if node.started_at]
    if not nodes:
        return None
    running = any(node.running for node in nodes)
    end = time.time() if running else max(node.finished_at or 0 for node in nodes)
    return end - min(node.started_at for node in nodes)


def build_state():
    simulation = current_simulation()
    manager = runners["manager"]
    mode = active_mode()
    contract_state = chain_view.state(simulation)
    config = settings.read_run_config()
    run_config = current_run["config"] or config
    if mode == "swarm":
        hospitals = [swarm_hospital(hospital) for hospital in (simulation or {}).get("hospitals", [])]
        run = {
            "current_round": swarm_progress.current_round,
            "completed_rounds": swarm_progress.completed_rounds,
            "total_rounds": int(run_config["rounds"]),
            "manager_phase": (contract_state or "not deployed").lower(),
            "elapsed_seconds": swarm_elapsed(),
        }
    else:
        defaults = {"phase": progress.default_phase, "round": 0, "epoch": 0, "epochs": 0, "metrics": None}
        hospitals = [
            {**hospital, **defaults, **progress.hospitals.get(hospital["name"], {})}
            for hospital in (simulation or {}).get("hospitals", [])
        ]
        end = manager.finished_at or time.time()
        run = {
            "current_round": progress.current_round,
            "completed_rounds": progress.completed_rounds,
            "total_rounds": int(run_config["rounds"]),
            "manager_phase": progress.manager_phase,
            "elapsed_seconds": (end - manager.started_at) if manager.started_at else None,
        }
    return {
        "run_id": current_run["id"],
        "mode": mode,
        "modes": list(settings.MODES),
        "splits": list(settings.DATA_SPLITS),
        "stage": run_stage(),
        "config": config,
        "run_config": run_config,
        "strategies": sorted(STRATEGIES),
        "dataset_limit": settings.dataset_limit(run_config),
        # Set when SWARMVISION_DATASET_LIMIT fixes the cap, so the form cannot change it.
        "dataset_limit_env": settings.ENV_DATASET_LIMIT,
        "services": {"chain": monitor.check_chain(), "ipfs": monitor.check_ipfs()},
        "contract": {
            "address": simulation["contract"]["address"] if simulation else None,
            "state": contract_state,
        },
        "processes": {name: runner.summary() for name, runner in runners.items()},
        "run": run,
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
    stored = settings.read_run_config()
    aggregation = body.get("aggregation", stored["aggregation"])
    mode = body.get("mode", stored["mode"])
    try:
        grace_seconds = int(body.get("grace_seconds", stored["grace_seconds"]))
    except (TypeError, ValueError):
        return refuse("The waiting time must be a whole number of seconds.", 400)
    if rounds < 1 or epochs < 1:
        return refuse("Rounds and epochs must be at least 1.", 400)
    if aggregation not in STRATEGIES:
        return refuse(f"Unknown aggregation strategy '{aggregation}'.", 400)
    split = body.get("split", stored["split"])
    try:
        round_seconds = int(body.get("round_seconds", stored["round_seconds"]))
        proximal_mu = float(body.get("proximal_mu", stored["proximal_mu"]))
    except (TypeError, ValueError):
        return refuse("The round time limit and the FedProx strength must be numbers.", 400)
    if mode not in settings.MODES:
        return refuse(f"Unknown mode '{mode}'.", 400)
    if split not in settings.DATA_SPLITS:
        return refuse(f"Unknown data split '{split}'.", 400)
    if grace_seconds < 5:
        return refuse("The waiting time must be at least 5 seconds.", 400)
    if round_seconds < 0 or (0 < round_seconds <= grace_seconds):
        return refuse("The round time limit must be longer than the waiting time, or 0 for none.", 400)
    if not 0 <= proximal_mu <= 10:
        return refuse("The FedProx strength must be between 0 and 10.", 400)
    try:
        dataset_limit = int(body.get("dataset_limit", stored["dataset_limit"]) or 0)
    except (TypeError, ValueError):
        return refuse("The number of training images must be a whole number.", 400)
    if dataset_limit != 0 and dataset_limit < settings.MIN_DATASET_LIMIT:
        return refuse(
            f"Use at least {settings.MIN_DATASET_LIMIT} training images, or 0 for all of them.", 400
        )
    saved = settings.write_run_config(
        {
            "rounds": rounds,
            "epochs": epochs,
            "aggregation": aggregation,
            "mode": mode,
            "grace_seconds": grace_seconds,
            "round_seconds": round_seconds,
            "split": split,
            "proximal_mu": proximal_mu,
            "dataset_limit": dataset_limit,
        }
    )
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
    swarm_progress.reset()
    current_run.update(id=history.new_run_id(), config=settings.read_run_config())
    if settings.ROUND_REPORTS_PATH.exists():
        settings.ROUND_REPORTS_PATH.unlink()
    shutil.rmtree(settings.NODE_REPORTS_DIR, ignore_errors=True)
    runners["setup"].start()
    return jsonify({"status": "success"})


@app.route("/api/hospitals/join", methods=["POST"])
def hospitals_join():
    if active_mode() == "swarm":
        return refuse("In swarm mode the hospitals are started as nodes.")
    if run_stage() != "ready":
        return refuse("Initialise the network first.")
    runners["collaborator"].start()
    return jsonify({"status": "success"})


@app.route("/api/training/start", methods=["POST"])
def start_training():
    if active_mode() == "swarm":
        return refuse("Swarm mode has no manager to start.")
    if run_stage() != "hospitals_joined":
        return refuse("The hospitals must join before training starts.")
    runners["manager"].start()
    return jsonify({"status": "success"})


# ------------------------------------------------------------- swarm nodes


@app.route("/api/nodes/start", methods=["POST"])
def start_nodes():
    """Start every hospital's node. From here on nothing coordinates them but the contract."""
    if active_mode() != "swarm":
        return refuse("Nodes exist only in swarm mode.")
    if run_stage() != "ready":
        return refuse("Initialise the network first.")
    for node in node_runners():
        node.start()
    return jsonify({"status": "success"})


@app.route("/api/nodes/<name>/<action>", methods=["POST"])
def control_node(name, action):
    """Stop one hospital's node, or start it again so that it rejoins the run."""
    if active_mode() != "swarm" or name not in NODE_NAMES or action not in ("start", "stop"):
        return refuse("Unknown node or action.", 404)
    node = runners[node_key(name)]
    if action == "stop":
        if not node.stop():
            return refuse(f"{name} is not running.")
    else:
        if run_stage() not in ("training", "stopped", "failed"):
            return refuse("There is no run for this node to join.")
        if not node.start():
            return refuse(f"{name} is already running.")
    return jsonify({"status": "success"})


@app.route("/api/stop", methods=["POST"])
def stop():
    stopped = [name for name, runner in runners.items() if runner.stop()]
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
