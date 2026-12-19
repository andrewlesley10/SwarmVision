"""Contract tests. Run with `brownie test` (uses Brownie's local development chain)."""
import brownie
import pytest


@pytest.fixture
def manager(accounts):
    return accounts[0]


@pytest.fixture
def hospitals(accounts):
    return accounts[1:4]


@pytest.fixture
def contract(FederatedLearning, manager):
    return FederatedLearning.deploy({"from": manager})


@pytest.fixture
def started(contract, manager, hospitals):
    """Contract in START state with three collaborators and a model."""
    contract.open({"from": manager})
    for hospital in hospitals:
        contract.add_collaborator(hospital, {"from": manager})
    contract.send_model(b"model", {"from": manager})
    contract.send_compile_info(b"compile", {"from": manager})
    contract.start({"from": manager})
    return contract


@pytest.fixture
def learning(started, manager, hospitals):
    for hospital in hospitals:
        started.retrieve_model({"from": hospital})
        started.retrieve_compile_info({"from": hospital})
    started.learning({"from": manager})
    return started


def test_starts_closed(contract):
    assert contract.get_state() == "CLOSE"


def test_state_machine_follows_the_expected_order(contract, manager):
    contract.open({"from": manager})
    assert contract.get_state() == "OPEN"
    assert "StartState" in contract.start({"from": manager}).events
    assert contract.get_state() == "START"
    assert "LearningState" in contract.learning({"from": manager}).events
    assert contract.get_state() == "LEARNING"
    assert "CloseState" in contract.close({"from": manager}).events
    assert contract.get_state() == "CLOSE"


def test_states_cannot_be_skipped(contract, manager):
    with brownie.reverts():
        contract.start({"from": manager})
    with brownie.reverts():
        contract.learning({"from": manager})


def test_only_the_manager_drives_the_state(contract, hospitals):
    with brownie.reverts():
        contract.open({"from": hospitals[0]})


def test_outsiders_cannot_retrieve_the_model(started, accounts):
    with brownie.reverts("Unauthorized user"):
        started.retrieve_model({"from": accounts[5]})


def test_collaborators_retrieve_the_published_model(started, hospitals):
    tx = started.retrieve_model({"from": hospitals[0]})
    assert tx.return_value == "0x" + b"model".hex()


def test_event_fires_when_the_last_collaborator_has_called(started, hospitals):
    first = started.retrieve_model({"from": hospitals[0]})
    second = started.retrieve_model({"from": hospitals[1]})
    last = started.retrieve_model({"from": hospitals[2]})

    assert "EveryCollaboratorHasCalledOnlyOnce" not in first.events
    assert "EveryCollaboratorHasCalledOnlyOnce" not in second.events
    assert last.events["EveryCollaboratorHasCalledOnlyOnce"]["functionName"] == "retrieve_model"


def test_a_collaborator_submits_weights_once_per_round(learning, hospitals):
    learning.send_weights(b"hash-1", {"from": hospitals[0]})
    with brownie.reverts():
        learning.send_weights(b"hash-2", {"from": hospitals[0]})


def test_full_round_then_next_round(learning, manager, hospitals):
    for index, hospital in enumerate(hospitals):
        learning.send_weights(f"hash-{index}".encode(), {"from": hospital})
    assert learning.retrieve_weights(hospitals[1], {"from": manager}) == "0x" + b"hash-1".hex()

    learning.reset_weights({"from": manager})
    tx = learning.send_aggregated_weights(b"global-1", {"from": manager})
    assert "AggregatedWeightsReady" in tx.events
    assert learning.get_aggregated_weights({"from": hospitals[0]}) == "0x" + b"global-1".hex()
    assert learning.retrieve_weights(hospitals[1], {"from": manager}) == "0x"

    # The next round accepts weights again.
    learning.send_weights(b"hash-next", {"from": hospitals[0]})
