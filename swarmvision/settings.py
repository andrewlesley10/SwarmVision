"""Single source of truth for paths, constants and run configuration.

This module must stay light (no TensorFlow import) because the Flask backend
imports it too.
"""
import json
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# ------------------------------------------------------------------ paths
DATASET_PATH = Path(
    os.environ.get("SWARMVISION_DATA_DIR", PROJECT_ROOT / "data" / "OralCancerHistopathology")
)
CONFIG_PATH = Path(os.environ.get("SWARMVISION_CONFIG", PROJECT_ROOT / "config" / "fl_config.json"))
RUNTIME_DIR = Path(os.environ.get("SWARMVISION_RUNTIME_DIR", PROJECT_ROOT / "runtime"))
SIMULATION_STATE_PATH = RUNTIME_DIR / "simulation.json"
ROUND_REPORTS_PATH = RUNTIME_DIR / "all_rounds.json"
NODE_REPORTS_DIR = RUNTIME_DIR / "nodes"  # swarm mode: one report file per hospital
KEYS_DIR = RUNTIME_DIR / "keys"  # swarm mode: each hospital's copy of the weights key
RUNS_DIR = Path(os.environ.get("SWARMVISION_RUNS_DIR", PROJECT_ROOT / "runs"))  # archive of finished runs

# ------------------------------------------------------------- blockchain
NETWORK = os.environ.get("SWARMVISION_NETWORK", "fl-local")
LOCAL_NETWORKS = ("development", "fl-local", "fl-docker")
# Where the chain and IPFS are reached. The defaults suit `make chain` and `make ipfs`;
# Docker Compose points them at its own services.
CHAIN_URL = os.environ.get("SWARMVISION_CHAIN_URL", "http://127.0.0.1:7545")
IPFS_API_URL = os.environ.get("SWARMVISION_IPFS_API_URL", "http://127.0.0.1:5001")
IPFS_MULTIADDR = os.environ.get("SWARMVISION_IPFS_MULTIADDR")  # e.g. /dns/ipfs/tcp/5001/http
EVENT_TIMEOUT_SECONDS = 25000
EVENT_POLL_SECONDS = 1.0

# ------------------------------------------------------------------- IPFS
IPFS_PIN = True

# ---------------------------------------------------------------- dataset
RANDOM_SEED = 42
SPLITS = ("train", "val", "test")
LABELS = ("Normal", "OSCC")  # index 0 = negative, index 1 = positive (cancer)
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
# Share of every on-disk split (train, val, test) that each hospital receives.
HOSPITAL_SPLIT = {"Alpha": 0.5, "Beta": 0.3, "Gamma": 0.2}
# "skewed" split: share of each class's training images per hospital, in the order
# of HOSPITAL_SPLIT. Alpha sees mostly Normal tissue and Gamma mostly OSCC.
# Validation and test images are always shared out evenly.
DATA_SPLITS = ("even", "skewed")
SKEWED_TRAIN_SHARES = {0: (0.70, 0.20, 0.10), 1: (0.30, 0.35, 0.35)}
# Optional cap on the number of training images, for quick smoke runs. When this
# variable is set it overrides `dataset_limit` in the run configuration.
ENV_DATASET_LIMIT = int(os.environ.get("SWARMVISION_DATASET_LIMIT", 0)) or None
# The smallest cap that still leaves every hospital a few images of each class.
MIN_DATASET_LIMIT = 30

# ------------------------------------------------------------------ model
HEIGHT = 224
WIDTH = 224
DEPTH = 3
NUM_CLASSES = len(LABELS)
BATCH_SIZE = 32
# Print the running training metrics every this many steps (0 turns it off).
LOG_EVERY_STEPS = int(os.environ.get("SWARMVISION_LOG_EVERY_STEPS", "10"))
# Swarm mode: a training hospital tells the contract it is alive this often.
HEARTBEAT_SECONDS = int(os.environ.get("SWARMVISION_HEARTBEAT_SECONDS", "30"))
COMPILE_INFO = {
    "loss": "BinaryCrossentropy",
    "optimizer": "Adam",
    "metrics": ["accuracy", "AUC"],
}

# ------------------------------------------------------------- run config
# mode "manager": a manager process aggregates. mode "swarm": the hospitals are equal
# peers, merge the weights themselves and vote on the result (no manager).
MODES = ("manager", "swarm")
DEFAULT_RUN_CONFIG = {
    "rounds": 3,
    "epochs": 5,
    "aggregation": "fedavg",
    "mode": "manager",
    # Swarm mode: how long a silent hospital is waited for once a majority has submitted.
    "grace_seconds": 120,
    # Swarm mode: longest a round stays open for submissions, whatever the heartbeats say.
    "round_seconds": 7200,
    # Swarm mode: encrypt the weights stored on IPFS with a key only the hospitals hold.
    "encrypt_weights": True,
    # "even": every hospital gets the same class mix. "skewed": the mixes differ.
    "split": "even",
    # FedProx: strength of the pull towards the global model during local training (0 = off).
    "proximal_mu": 0.0,
    # Cap on the number of training images, for quick runs (0 = all images).
    "dataset_limit": 0,
}


def read_run_config():
    """Return the run configuration (rounds, epochs, aggregation)."""
    config = dict(DEFAULT_RUN_CONFIG)
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH) as f:
            config.update(json.load(f))
    return config


def dataset_limit(config=None):
    """The cap on training images, or None for all of them.

    SWARMVISION_DATASET_LIMIT wins when it is set; otherwise `dataset_limit`
    from `config` (default: the stored run configuration) is used.
    """
    if ENV_DATASET_LIMIT:
        return ENV_DATASET_LIMIT
    config = read_run_config() if config is None else config
    return int(config.get("dataset_limit") or 0) or None


def write_run_config(updates):
    """Merge `updates` into the stored run configuration and return it."""
    config = read_run_config()
    config.update(updates)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=4)
        f.write("\n")
    return config
