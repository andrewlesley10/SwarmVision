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
RUNS_DIR = PROJECT_ROOT / "runs"  # archive of finished runs

# ------------------------------------------------------------- blockchain
NETWORK = os.environ.get("SWARMVISION_NETWORK", "fl-local")
LOCAL_NETWORKS = ("development", "fl-local")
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
# Optional cap on the number of training images, for quick smoke runs.
DATASET_LIMIT = int(os.environ.get("SWARMVISION_DATASET_LIMIT", 0)) or None

# ------------------------------------------------------------------ model
HEIGHT = 224
WIDTH = 224
DEPTH = 3
NUM_CLASSES = len(LABELS)
BATCH_SIZE = 32
# Print the running training metrics every this many steps (0 turns it off).
LOG_EVERY_STEPS = int(os.environ.get("SWARMVISION_LOG_EVERY_STEPS", "10"))
COMPILE_INFO = {
    "loss": "BinaryCrossentropy",
    "optimizer": "Adam",
    "metrics": ["accuracy", "AUC"],
}

# ------------------------------------------------------------- run config
DEFAULT_RUN_CONFIG = {"rounds": 3, "epochs": 5, "aggregation": "fedavg"}


def read_run_config():
    """Return the run configuration (rounds, epochs, aggregation)."""
    config = dict(DEFAULT_RUN_CONFIG)
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH) as f:
            config.update(json.load(f))
    return config


def write_run_config(updates):
    """Merge `updates` into the stored run configuration and return it."""
    config = read_run_config()
    config.update(updates)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=4)
        f.write("\n")
    return config
