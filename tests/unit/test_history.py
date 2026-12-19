import pytest

from backend import history
from swarmvision import settings


def make_state(stage="completed", aggregation="fedavg"):
    return {
        "stage": stage,
        "run_config": {"rounds": 2, "epochs": 1, "aggregation": aggregation},
        "dataset_limit": None,
        "contract": {"address": "0xabc", "state": "CLOSE"},
        "run": {"completed_rounds": 2, "total_rounds": 2},
        "processes": {
            "setup": {"started_at": 1_800_000_000.0, "finished_at": 1_800_000_010.0},
            "collaborator": {"started_at": 1_800_000_020.0, "finished_at": 1_800_000_100.0},
            "manager": {"started_at": 1_800_000_030.0, "finished_at": 1_800_000_090.0},
        },
    }


REPORTS = [{"round": 1, "metrics": {"loss": 0.6, "accuracy": 0.7, "auc": 0.8}}]
LOGS = {"manager": [{"index": 0, "time": 1.0, "text": "FL ROUND 1/2", "kind": "info"}]}


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RUNS_DIR", tmp_path)
    return tmp_path


def test_a_saved_run_can_be_loaded_again():
    history.save("20270115-101500", make_state(), LOGS, REPORTS, [{"block": 1}])

    run = history.load("20270115-101500")
    assert run["summary"]["status"] == "completed"
    assert run["summary"]["accuracy"] == 0.7
    assert run["summary"]["finished_at"] == 1_800_000_100.0
    assert run["reports"] == REPORTS
    assert run["audit"] == [{"block": 1}]
    assert history.load_logs("20270115-101500", "manager") == LOGS["manager"]
    assert history.load_logs("20270115-101500", "setup") == []


def test_runs_are_listed_newest_first():
    history.save("20270115-101500", make_state(), {}, REPORTS, [])
    history.save("20270116-090000", make_state(), {}, REPORTS, [])
    assert [run["id"] for run in history.list_runs()] == ["20270116-090000", "20270115-101500"]


def test_search_matches_status_and_aggregation():
    history.save("20270115-101500", make_state(), {}, REPORTS, [])
    history.save("20270116-090000", make_state("stopped", "similarity"), {}, [], [])

    assert [run["id"] for run in history.list_runs("similarity")] == ["20270116-090000"]
    assert [run["id"] for run in history.list_runs("completed fedavg")] == ["20270115-101500"]
    assert history.list_runs("nothing like this") == []


def test_unknown_run_returns_nothing():
    assert history.load("20270101-000000") is None


@pytest.mark.parametrize("run_id", ["../config", "2027", "", "20270115-101500/.."])
def test_invalid_run_ids_are_rejected(run_id):
    with pytest.raises(ValueError):
        history.load(run_id)
