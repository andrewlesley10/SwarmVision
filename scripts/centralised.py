"""Centralised baseline: the same CNN trained on every hospital's data in one place.

This is the upper reference for federated learning: what the model reaches when
privacy is ignored and all images are pooled. It needs neither the chain nor IPFS.

    python -m scripts.centralised
"""
import json

from swarmvision import settings
from swarmvision.data import create_hospitals, make_dataset, pooled_samples
from swarmvision.evaluation import evaluate_global_model
from swarmvision.model import create_model, set_reproducibility
from swarmvision.training import train_one_round

RESULT_PATH = settings.RUNTIME_DIR / "centralised.json"


def main():
    set_reproducibility()
    run_config = settings.read_run_config()
    # The same number of passes over the data as a federated run is allowed.
    epochs = int(run_config["rounds"]) * int(run_config["epochs"])

    hospitals = create_hospitals(split="even")
    datasets = {
        "train": make_dataset(pooled_samples(hospitals, "train"), training=True),
        "val": make_dataset(pooled_samples(hospitals, "val")),
        "test": make_dataset(pooled_samples(hospitals, "test")),
    }
    print(f"Centralised baseline: up to {epochs} epochs on the pooled training images")

    model = create_model()
    train_one_round(model, datasets, epochs, settings.COMPILE_INFO, proximal_mu=0)
    report = evaluate_global_model(model, datasets["test"], 1, datasets["val"])

    settings.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    with open(RESULT_PATH, "w") as f:
        json.dump(report, f, indent=2)
    metrics = report["metrics"]
    print(
        f"Centralised result - Accuracy: {metrics['accuracy']:.4f}, "
        f"balanced accuracy {metrics['balanced_accuracy']:.4f}, AUC: {metrics['auc']:.4f}"
    )
    print(report["report"])
    print(f"Saved to {RESULT_PATH}")


if __name__ == "__main__":
    main()
