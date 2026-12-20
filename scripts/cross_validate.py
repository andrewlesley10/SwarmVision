"""Cross-validation of the CNN over the original (non-augmented) images.

The dataset's own test folder has 126 images, so one run's accuracy is uncertain
by several points. Here every original image is tested exactly once: the images
are cut into folds with the same class mix, the model is trained on the other
folds (augmented on the fly) and tested on the held-out one.

This trains centrally, to measure what the model and the data can do. It needs
neither the chain nor IPFS.

    python -m scripts.cross_validate            # 5 folds
    python -m scripts.cross_validate 3          # 3 folds
"""
import json
import random
import sys

import numpy as np

from swarmvision import settings
from swarmvision.data import make_dataset, scan_dataset
from swarmvision.evaluation import evaluate_global_model
from swarmvision.model import create_model, set_reproducibility
from swarmvision.training import train_one_round

RESULT_PATH = settings.RUNTIME_DIR / "cross_validation.json"
AUGMENTED_PREFIX = "aug_"
REPORTED = ("accuracy", "balanced_accuracy", "auc", "sensitivity", "specificity")


def original_images(limit=None):
    """Every image that is not an augmented copy, from all three folders."""
    pools = scan_dataset()
    samples = [
        sample
        for split in settings.SPLITS
        for sample in pools[split]
        if not sample[0].rsplit("/", 1)[-1].startswith(AUGMENTED_PREFIX)
    ]
    random.Random(settings.RANDOM_SEED).shuffle(samples)
    if limit:
        per_class = limit // len(settings.LABELS)
        samples = [s for label in range(len(settings.LABELS)) for s in [x for x in samples if x[1] == label][:per_class]]
        random.Random(settings.RANDOM_SEED).shuffle(samples)
    return samples


def stratified_folds(samples, count):
    """Cut `samples` into `count` folds with the same class mix."""
    folds = [[] for _ in range(count)]
    for label in range(len(settings.LABELS)):
        for position, sample in enumerate(s for s in samples if s[1] == label):
            folds[position % count].append(sample)
    return folds


def summarise(fold_metrics):
    """Mean, standard deviation and a 95% interval of each metric across the folds."""
    summary = {}
    for key in REPORTED:
        values = np.array([metrics[key] for metrics in fold_metrics])
        spread = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        half_width = 1.96 * spread / np.sqrt(len(values))
        summary[key] = {
            "mean": float(values.mean()),
            "std": spread,
            "low": float(max(values.mean() - half_width, 0.0)),
            "high": float(min(values.mean() + half_width, 1.0)),
        }
    return summary


def main():
    fold_count = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    set_reproducibility()
    run_config = settings.read_run_config()
    epochs = int(run_config["rounds"]) * int(run_config["epochs"])

    samples = original_images(settings.dataset_limit(run_config))
    folds = stratified_folds(samples, fold_count)
    print(f"Cross-validation: {len(samples)} original images, {fold_count} folds, up to {epochs} epochs each")

    fold_metrics = []
    for index, test_fold in enumerate(folds):
        rest = [sample for other, fold in enumerate(folds) if other != index for sample in fold]
        # One tenth of the remaining images decides when to stop; it is never the test fold.
        validation = stratified_folds(rest, 10)[0]
        chosen = set(validation)
        datasets = {
            "train": make_dataset([s for s in rest if s not in chosen], training=True),
            "val": make_dataset(validation),
            "test": make_dataset(test_fold),
        }
        print(f"Fold {index + 1}/{fold_count}: {len(rest) - len(validation)} train, {len(validation)} validation, {len(test_fold)} test")
        model = create_model()
        train_one_round(model, datasets, epochs, settings.COMPILE_INFO, proximal_mu=0)
        metrics = evaluate_global_model(model, datasets["test"], index + 1, datasets["val"])["metrics"]
        fold_metrics.append(metrics)
        print(
            f"Fold {index + 1} result - Accuracy: {metrics['accuracy']:.4f}, "
            f"balanced accuracy {metrics['balanced_accuracy']:.4f}, AUC: {metrics['auc']:.4f}"
        )

    summary = summarise(fold_metrics)
    settings.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    with open(RESULT_PATH, "w") as f:
        json.dump({"folds": fold_metrics, "summary": summary, "images": len(samples)}, f, indent=2)
    print("Cross-validation summary (mean, 95% interval):")
    for key, value in summary.items():
        print(f"- {key}: {value['mean']:.3f} ({value['low']:.3f} to {value['high']:.3f})")
    print(f"Saved to {RESULT_PATH}")


if __name__ == "__main__":
    main()
