from backend.progress import SwarmProgress


def feed(progress, name, lines):
    for line in lines:
        progress.on_node_line(name, line)


def test_swarm_progress_follows_a_node_through_a_round():
    progress = SwarmProgress()
    feed(progress, "Alpha", ["Node Alpha ready (0xabc)"])
    assert progress.hospitals["Alpha"]["phase"] == "ready"

    feed(progress, "Alpha", ["Round 1/3 - training", "Epoch 2/5"])
    assert progress.hospitals["Alpha"] == {**progress.hospitals["Alpha"], "phase": "training", "round": 1, "epoch": 2, "epochs": 5}
    assert progress.current_round == 1

    feed(progress, "Alpha", ["4/4 - 5s - loss: 0.6 - accuracy: 0.7 - auc: 0.8 - val_loss: 0.5 - val_accuracy: 0.9"])
    assert progress.hospitals["Alpha"]["metrics"]["val_accuracy"] == 0.9

    feed(progress, "Alpha", ["Round 1/3 - weights submitted: Qm123"])
    assert progress.hospitals["Alpha"]["phase"] == "submitted"
    feed(progress, "Alpha", ["Round 1/3 - merging 3 of 3 models"])
    assert progress.hospitals["Alpha"]["phase"] == "merging"
    feed(progress, "Alpha", ["Round 1/3 - voted for Qm456"])
    assert progress.hospitals["Alpha"]["phase"] == "voted"
    assert progress.completed_rounds == 0

    feed(progress, "Alpha", ["Round 1/3 finalised - global model Qm456 on own test set: loss: 0.5"])
    assert progress.hospitals["Alpha"]["phase"] == "synced"
    assert progress.completed_rounds == 1


def test_swarm_progress_marks_a_missed_round_and_the_end():
    progress = SwarmProgress()
    feed(progress, "Gamma", ["Missed round 2 - the other hospitals went on without this one"])
    assert progress.hospitals["Gamma"]["phase"] == "rejoining"
    assert not progress.finished
    feed(progress, "Gamma", ["Swarm learning finished"])
    assert progress.hospitals["Gamma"]["phase"] == "finished"
    assert progress.finished
