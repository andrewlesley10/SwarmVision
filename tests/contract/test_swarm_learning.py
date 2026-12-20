"""Contract tests for swarm learning. Run with `brownie test`."""
import brownie
import pytest

SUBMIT, MERGE, DONE = 0, 1, 2
GRACE = 60
ROUND_LIMIT = 1000


@pytest.fixture
def peers(accounts):
    return accounts[1:4]


@pytest.fixture
def outsider(accounts):
    return accounts[5]


@pytest.fixture
def swarm(SwarmLearning, accounts, peers):
    return SwarmLearning.deploy(peers, 2, GRACE, ROUND_LIMIT, b"model", b"compile", {"from": accounts[0]})


def submit_all(swarm, peers):
    for index, peer in enumerate(peers):
        swarm.submitWeights(f"weights-{index}", {"from": peer})


def test_deployment(swarm, peers):
    assert list(swarm.getPeers()) == [peer.address for peer in peers]
    assert swarm.quorum() == 2
    assert swarm.status() == (1, SUBMIT, 0, 0, 2)
    assert swarm.model() == "0x" + b"model".hex()


def test_needs_three_distinct_peers(SwarmLearning, accounts):
    with brownie.reverts("At least three peers are needed"):
        SwarmLearning.deploy(accounts[1:3], 1, GRACE, 0, b"m", b"c", {"from": accounts[0]})
    with brownie.reverts("A peer is listed twice"):
        SwarmLearning.deploy(
            [accounts[1], accounts[2], accounts[1]], 1, GRACE, 0, b"m", b"c", {"from": accounts[0]}
        )


def test_deployer_has_no_special_rights(swarm, accounts):
    with brownie.reverts("Only a registered peer can call this"):
        swarm.submitWeights("hash", {"from": accounts[0]})
    with brownie.reverts("Only a registered peer can call this"):
        swarm.closeSubmissions({"from": accounts[0]})


def test_outsider_cannot_take_part(swarm, outsider):
    with brownie.reverts("Only a registered peer can call this"):
        swarm.submitWeights("hash", {"from": outsider})
    with brownie.reverts("Only a registered peer can call this"):
        swarm.heartbeat({"from": outsider})


def test_one_submission_per_round(swarm, peers):
    swarm.submitWeights("hash", {"from": peers[0]})
    with brownie.reverts("Already submitted this round"):
        swarm.submitWeights("other", {"from": peers[0]})


def test_all_submissions_open_the_merge(swarm, peers):
    submit_all(swarm, peers[:2])
    assert swarm.status()[1] == SUBMIT
    tx = swarm.submitWeights("weights-2", {"from": peers[2]})
    assert tx.events["QuorumReached"]["accepted"] == 3
    assert swarm.status()[1] == MERGE
    assert swarm.acceptedCount(1) == 3
    assert swarm.acceptedWeights(1, 0) == (peers[0].address, "weights-0")


def test_majority_vote_finalises_the_round(swarm, peers):
    submit_all(swarm, peers)
    swarm.submitMerged("merged", {"from": peers[0]})
    assert swarm.status()[1] == MERGE
    tx = swarm.submitMerged("merged", {"from": peers[1]})
    assert tx.events["RoundFinalised"]["mergedHash"] == "merged"
    assert swarm.globalModel(1) == "merged"
    assert swarm.status() == (2, SUBMIT, 0, 0, 2)


def test_cannot_vote_twice_or_before_the_merge(swarm, peers):
    with brownie.reverts("The round is not being merged"):
        swarm.submitMerged("merged", {"from": peers[0]})
    submit_all(swarm, peers)
    swarm.submitMerged("merged", {"from": peers[0]})
    with brownie.reverts("Already voted"):
        swarm.submitMerged("merged", {"from": peers[0]})


def test_a_wrong_vote_is_outvoted(swarm, peers):
    submit_all(swarm, peers)
    swarm.submitMerged("tampered", {"from": peers[0]})
    swarm.submitMerged("merged", {"from": peers[1]})
    swarm.submitMerged("merged", {"from": peers[2]})
    assert swarm.globalModel(1) == "merged"


def test_full_disagreement_repeats_the_vote(swarm, peers):
    submit_all(swarm, peers)
    swarm.submitMerged("a", {"from": peers[0]})
    swarm.submitMerged("b", {"from": peers[1]})
    tx = swarm.submitMerged("c", {"from": peers[2]})
    assert "RoundDisputed" in tx.events
    assert swarm.status() == (1, MERGE, 3, 0, 2)
    assert swarm.attempt() == 1
    swarm.submitMerged("merged", {"from": peers[0]})
    swarm.submitMerged("merged", {"from": peers[1]})
    assert swarm.globalModel(1) == "merged"


def test_two_of_three_continue_after_the_grace_period(swarm, peers, chain):
    submit_all(swarm, peers[:2])
    assert not swarm.canClose()
    with brownie.reverts("The round cannot be closed yet"):
        swarm.closeSubmissions({"from": peers[0]})

    chain.sleep(GRACE + 1)
    chain.mine()
    assert swarm.canClose()
    tx = swarm.closeSubmissions({"from": peers[0]})
    assert tx.events["QuorumReached"]["accepted"] == 2
    assert swarm.acceptedCount(1) == 2

    swarm.submitMerged("merged", {"from": peers[0]})
    swarm.submitMerged("merged", {"from": peers[1]})
    assert swarm.status()[0] == 2


def test_a_heartbeat_keeps_a_slow_peer_in_the_round(swarm, peers, chain):
    submit_all(swarm, peers[:2])
    chain.sleep(GRACE - 10)
    swarm.heartbeat({"from": peers[2]})
    chain.sleep(20)
    chain.mine()
    assert not swarm.canClose()
    swarm.submitWeights("weights-2", {"from": peers[2]})
    assert swarm.acceptedCount(1) == 3


def test_heartbeats_cannot_hold_a_round_open_past_its_time_limit(swarm, peers, chain):
    submit_all(swarm, peers[:2])
    for _ in range(ROUND_LIMIT // (GRACE - 10) + 1):
        chain.sleep(GRACE - 10)
        swarm.heartbeat({"from": peers[2]})
        if swarm.canClose():
            break
    assert swarm.canClose()
    swarm.closeSubmissions({"from": peers[0]})
    assert swarm.acceptedCount(1) == 2


def test_the_time_limit_starts_again_every_round(swarm, peers, chain):
    chain.sleep(ROUND_LIMIT + 1)
    submit_all(swarm, peers)
    swarm.submitMerged("merged", {"from": peers[0]})
    swarm.submitMerged("merged", {"from": peers[1]})
    submit_all(swarm, peers[:2])
    swarm.heartbeat({"from": peers[2]})
    assert not swarm.canClose()


def test_no_time_limit_when_it_is_zero(SwarmLearning, accounts, peers, chain):
    swarm = SwarmLearning.deploy(peers, 1, GRACE, 0, b"m", b"c", {"from": accounts[0]})
    submit_all(swarm, peers[:2])
    chain.sleep(GRACE - 10)
    swarm.heartbeat({"from": peers[2]})
    chain.sleep(GRACE - 10)
    chain.mine()
    assert not swarm.canClose()


def test_one_peer_alone_cannot_continue(swarm, peers, chain):
    swarm.submitWeights("weights-0", {"from": peers[0]})
    chain.sleep(GRACE * 100)
    chain.mine()
    assert not swarm.canClose()
    with brownie.reverts("The round cannot be closed yet"):
        swarm.closeSubmissions({"from": peers[0]})
    with brownie.reverts("The round is not being merged"):
        swarm.submitMerged("merged", {"from": peers[0]})
    assert swarm.status() == (1, SUBMIT, 1, 0, 2)


def test_late_submission_is_rejected_and_the_peer_joins_the_next_round(swarm, peers, chain):
    submit_all(swarm, peers[:2])
    chain.sleep(GRACE + 1)
    swarm.closeSubmissions({"from": peers[1]})
    with brownie.reverts("Submissions are closed for this round"):
        swarm.submitWeights("late", {"from": peers[2]})

    # The peer that missed the submissions may still check the merge and vote.
    swarm.submitMerged("merged", {"from": peers[2]})
    swarm.submitMerged("merged", {"from": peers[0]})
    assert swarm.globalModel(1) == "merged"
    swarm.submitWeights("round-2", {"from": peers[2]})
    assert swarm.hasSubmitted(2, peers[2])


def test_last_round_finishes_the_run(swarm, peers):
    for round_number in (1, 2):
        submit_all(swarm, peers)
        swarm.submitMerged(f"merged-{round_number}", {"from": peers[0]})
        tx = swarm.submitMerged(f"merged-{round_number}", {"from": peers[1]})
    assert "Finished" in tx.events
    assert swarm.status()[1] == DONE
    assert swarm.globalModel(2) == "merged-2"
    with brownie.reverts("Submissions are closed for this round"):
        swarm.submitWeights("more", {"from": peers[0]})
