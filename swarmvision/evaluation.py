"""Global model evaluation and the per-round report file."""
import json

import numpy as np
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score

from swarmvision import settings

DEFAULT_THRESHOLD = 0.5


def oscc_score(probabilities):
    """Share of the model's two outputs that goes to OSCC, between 0 and 1.

    A score above 0.5 is the same decision as picking the larger output.
    """
    probabilities = np.asarray(probabilities, dtype=float)
    total = probabilities.sum(axis=1)
    return np.divide(
        probabilities[:, 1], total, out=np.full(len(probabilities), DEFAULT_THRESHOLD), where=total > 0
    )


def summarise_predictions(y_true, y_pred):
    """Metrics that stay meaningful when one class is much larger than the other.

    Returns (metrics, confusion matrix as [[tn, fp], [fn, tp]]).
    """
    matrix = confusion_matrix(y_true, y_pred, labels=[0, 1])
    (tn, fp), (fn, tp) = matrix
    specificity = tn / (tn + fp) if tn + fp else 0.0  # Normal images recognised
    sensitivity = tp / (tp + fn) if tp + fn else 0.0  # OSCC images recognised
    precision = tp / (tp + fp) if tp + fp else 0.0
    f1 = 2 * precision * sensitivity / (precision + sensitivity) if precision + sensitivity else 0.0
    metrics = {
        "accuracy": float((tn + tp) / max(matrix.sum(), 1)),
        "balanced_accuracy": float((sensitivity + specificity) / 2),
        "sensitivity": float(sensitivity),
        "specificity": float(specificity),
        "f1": float(f1),
    }
    return metrics, matrix.tolist()


def best_threshold(y_true, scores):
    """The OSCC score cut-off with the highest balanced accuracy.

    Ties go to the cut-off nearest 0.5, so the default is kept unless another is better.
    """
    y_true, scores = np.asarray(y_true), np.asarray(scores, dtype=float)
    values = np.unique(scores)
    candidates = np.concatenate(([DEFAULT_THRESHOLD], (values[:-1] + values[1:]) / 2))

    def quality(threshold):
        metrics, _ = summarise_predictions(y_true, (scores > threshold).astype(int))
        return metrics["balanced_accuracy"], -abs(threshold - DEFAULT_THRESHOLD)

    return float(max(candidates, key=quality))


def predict(model, dataset):
    """Return (true class indices, model outputs) for every image in `dataset`."""
    y_true, y_prob = [], []
    for images, labels in dataset:
        y_prob.append(model.predict_on_batch(images))
        y_true.append(labels.numpy())
    return np.argmax(np.concatenate(y_true), axis=1), np.concatenate(y_prob)


def evaluate_global_model(model, test_dataset, round_number, val_dataset=None):
    """Evaluate `model` on the test data and return the report for one round.

    With `val_dataset`, the decision threshold is also tuned on the validation data
    and the test results at that threshold are reported under "tuned".
    """
    loss = model.evaluate(test_dataset, verbose=0)[0]
    y_true, y_prob = predict(model, test_dataset)
    scores = oscc_score(y_prob)
    y_pred = (scores > DEFAULT_THRESHOLD).astype(int)
    metrics, matrix = summarise_predictions(y_true, y_pred)

    report = {
        "round": round_number,
        "metrics": {"loss": float(loss), **metrics, "auc": float(roc_auc_score(y_true, y_prob[:, 1]))},
        "report": classification_report(
            y_true, y_pred, labels=[0, 1], target_names=list(settings.LABELS), zero_division=0
        ),
        "confusion_matrix": matrix,
    }

    if val_dataset is not None:
        val_true, val_prob = predict(model, val_dataset)
        threshold = best_threshold(val_true, oscc_score(val_prob))
        tuned_metrics, tuned_matrix = summarise_predictions(y_true, (scores > threshold).astype(int))
        report["tuned"] = {
            "threshold": threshold,
            "metrics": tuned_metrics,
            "confusion_matrix": tuned_matrix,
        }
    return report


def format_round(report):
    metrics = report["metrics"]
    lines = [
        "Global Model Update Complete",
        f"Round {report['round']} Metrics:",
        f"- Loss: {metrics['loss']:.4f}",
        f"- Accuracy: {metrics['accuracy']:.4f}",
        f"- Balanced accuracy: {metrics['balanced_accuracy']:.4f}",
        f"- AUC: {metrics['auc']:.4f}",
        f"- OSCC recall: {metrics['sensitivity']:.4f}",
        f"- Normal recall: {metrics['specificity']:.4f}",
    ]
    tuned = report.get("tuned")
    if tuned:
        lines.append(
            f"- Tuned threshold {tuned['threshold']:.3f}: "
            f"Accuracy: {tuned['metrics']['accuracy']:.4f}, "
            f"balanced accuracy {tuned['metrics']['balanced_accuracy']:.4f}, "
            f"OSCC recall {tuned['metrics']['sensitivity']:.4f}, "
            f"Normal recall {tuned['metrics']['specificity']:.4f}"
        )
    lines += ["Classification Report:", report["report"]]
    return "\n".join(lines)


def save_round_reports(reports, path=None):
    """Write the reports of the current run, replacing any earlier run."""
    path = path or settings.ROUND_REPORTS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(reports, f, indent=4)
