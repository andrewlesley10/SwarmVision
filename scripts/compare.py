"""Print the saved runs side by side, to compare modes and strategies.

Every run made from the dashboard is saved under `runs/`. Run the system once
per setting (mode, aggregation, FedProx strength, data split), then:

    python -m scripts.compare
"""
import json

from backend import history
from scripts.centralised import RESULT_PATH as CENTRALISED_PATH
from swarmvision.evaluation import metrics_from_matrix


def describe(run):
    config = run["summary"]["config"]
    label = f"{run['summary'].get('mode', 'manager')} / {config['aggregation']}"
    if float(config.get("proximal_mu", 0)) > 0:
        label += f" + FedProx {config['proximal_mu']}"
    if config.get("split", "even") != "even":
        label += f" / {config['split']} split"
    return label


def main():
    rows = []
    for summary in history.list_runs():
        run = history.load(summary["id"])
        if summary["status"] != "completed" or not run["reports"]:
            continue
        final = run["reports"][-1]
        metrics = {**metrics_from_matrix(final["confusion_matrix"]), **final["metrics"]}
        sample = " (sample)" if summary.get("dataset_limit") else ""
        rows.append((summary["id"], describe(run) + sample, summary["rounds_completed"], metrics))

    if CENTRALISED_PATH.exists():
        with open(CENTRALISED_PATH) as f:
            rows.append(("-", "centralised baseline", "-", json.load(f)["metrics"]))

    if not rows:
        print("No completed runs to compare yet.")
        return
    print(f"{'run':<17}{'setting':<44}{'rounds':>7}{'acc.':>8}{'bal.acc.':>10}{'AUC':>8}{'OSCC rec.':>11}{'Normal rec.':>13}")
    for run_id, label, rounds, metrics in rows:
        print(
            f"{run_id:<17}{label:<44}{rounds!s:>7}{metrics['accuracy']:>8.3f}"
            f"{metrics['balanced_accuracy']:>10.3f}{metrics['auc']:>8.3f}"
            f"{metrics['sensitivity']:>11.3f}{metrics['specificity']:>13.3f}"
        )


if __name__ == "__main__":
    main()
