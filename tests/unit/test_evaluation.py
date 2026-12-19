import numpy as np

from swarmvision.evaluation import best_threshold, format_round, oscc_score, summarise_predictions


def test_oscc_score_matches_argmax_at_half():
    probabilities = np.array([[0.9, 0.2], [0.3, 0.6], [0.5, 0.5], [0.0, 0.0]])
    scores = oscc_score(probabilities)
    assert np.allclose(scores, [0.2 / 1.1, 0.6 / 0.9, 0.5, 0.5])
    assert list((scores > 0.5).astype(int)) == [0, 1, 0, 0]


def test_summarise_predictions_on_imbalanced_data():
    # The round-8 result of the saved run: 19 of 31 Normal and 91 of 95 OSCC correct.
    y_true = np.array([0] * 31 + [1] * 95)
    y_pred = np.array([0] * 19 + [1] * 12 + [0] * 4 + [1] * 91)
    metrics, matrix = summarise_predictions(y_true, y_pred)
    assert matrix == [[19, 12], [4, 91]]
    assert np.isclose(metrics["accuracy"], 110 / 126)
    assert np.isclose(metrics["specificity"], 19 / 31)
    assert np.isclose(metrics["sensitivity"], 91 / 95)
    assert np.isclose(metrics["balanced_accuracy"], (19 / 31 + 91 / 95) / 2)


def test_always_predicting_the_majority_scores_half_balanced_accuracy():
    y_true = np.array([0] * 31 + [1] * 95)
    metrics, _ = summarise_predictions(y_true, np.ones_like(y_true))
    assert np.isclose(metrics["accuracy"], 95 / 126)
    assert metrics["balanced_accuracy"] == 0.5


def test_best_threshold_separates_the_classes():
    y_true = np.array([0, 0, 0, 1, 1, 1])
    scores = np.array([0.55, 0.60, 0.70, 0.80, 0.90, 0.95])
    threshold = best_threshold(y_true, scores)
    assert 0.70 < threshold < 0.80


def test_best_threshold_keeps_the_default_when_nothing_is_better():
    y_true = np.array([0, 0, 1, 1])
    scores = np.array([0.1, 0.2, 0.8, 0.9])
    assert best_threshold(y_true, scores) == 0.5


def test_format_round_keeps_the_lines_the_dashboard_reads():
    metrics, matrix = summarise_predictions(np.array([0, 1]), np.array([0, 1]))
    report = {
        "round": 2,
        "metrics": {"loss": 0.3, "auc": 0.9, **metrics},
        "report": "report text",
        "confusion_matrix": matrix,
        "tuned": {"threshold": 0.4, "metrics": metrics, "confusion_matrix": matrix},
    }
    text = format_round(report)
    assert text.startswith("Global Model Update Complete")
    assert "- Balanced accuracy: 1.0000" in text
    assert "Tuned threshold 0.400" in text
