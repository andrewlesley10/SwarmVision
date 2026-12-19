"""Global model evaluation and the per-round report file."""
import json

import numpy as np
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score

from swarmvision import settings


def evaluate_global_model(model, test_dataset, round_number):
    """Evaluate `model` and return the report for one round."""
    loss, accuracy = model.evaluate(test_dataset, verbose=0)[:2]

    y_true, y_prob = [], []
    for images, labels in test_dataset:
        y_prob.append(model.predict_on_batch(images))
        y_true.append(labels.numpy())
    y_prob = np.concatenate(y_prob)
    y_true = np.argmax(np.concatenate(y_true), axis=1)
    y_pred = np.argmax(y_prob, axis=1)

    return {
        "round": round_number,
        "metrics": {
            "loss": float(loss),
            "accuracy": float(accuracy),
            "auc": float(roc_auc_score(y_true, y_prob[:, 1])),
        },
        "report": classification_report(
            y_true, y_pred, labels=[0, 1], target_names=list(settings.LABELS), zero_division=0
        ),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
    }


def format_round(report):
    metrics = report["metrics"]
    return "\n".join(
        [
            "Global Model Update Complete",
            f"Round {report['round']} Metrics:",
            f"- Loss: {metrics['loss']:.4f}",
            f"- Accuracy: {metrics['accuracy']:.4f}",
            f"- AUC: {metrics['auc']:.4f}",
            "Classification Report:",
            report["report"],
        ]
    )


def save_round_reports(reports, path=None):
    """Write the reports of the current run, replacing any earlier run."""
    path = path or settings.ROUND_REPORTS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(reports, f, indent=4)
