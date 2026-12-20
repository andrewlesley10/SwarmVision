"""Collaborators: every hospital trains locally and submits its weights each round.

All hospitals are simulated in this one process, one after the other.

    python -m scripts.collaborator
"""
from swarmvision import settings
from swarmvision.chain import EventCursor, load_contract
from swarmvision.data import load_simulation_state, make_dataset
from swarmvision.model import decode_compile_info, decode_model, set_reproducibility
from swarmvision.storage import WeightStore
from swarmvision.training import train_one_round


def retrieve_model(contract, hospital):
    """Fetch the model and compile information published by the manager.

    Returns the compile information, which is needed again every round.
    """
    model_tx = contract.retrieve_model({"from": hospital.address})
    model_tx
    compile_tx = contract.retrieve_compile_info({"from": hospital.address})
    compile_tx

    hospital.model = decode_model(model_tx.return_value)
    return decode_compile_info(compile_tx.return_value)


def train_and_submit(contract, store, hospital, datasets, epochs, compile_info):
    """One local training round, then publish the weights hash on chain."""
    metrics = train_one_round(hospital.model, datasets, epochs, compile_info)
    weights_hash = store.put(hospital.model.get_weights())
    contract.send_weights(weights_hash, {"from": hospital.address})
    return metrics


def retrieve_aggregated_weights(contract, store, hospital):
    tx = contract.retrieve_aggregated_weights({"from": hospital.address})
    tx
    hospital.model.set_weights(store.get(tx.return_value))


def print_summary(evaluations):
    print("RESULTS - hospitals' local performance per round")
    for name, rounds in evaluations.items():
        print(f"{name}:")
        for round_number, metrics in enumerate(rounds, start=1):
            line = ", ".join(f"{key}: {value:.3f}" for key, value in metrics.items())
            print(f"\tRound {round_number}: {line}")


def main():
    set_reproducibility()
    run_config = settings.read_run_config()
    num_rounds = int(run_config["rounds"])
    epochs = int(run_config["epochs"])

    hospitals, contract_info = load_simulation_state()
    contract = load_contract(contract_info["address"])
    events = EventCursor(contract, from_block=contract_info["deploy_block"])
    store = WeightStore()

    datasets = {
        name: {
            "train": make_dataset(hospital.dataset["train"], training=True),
            "val": make_dataset(hospital.dataset["val"]),
            "test": make_dataset(hospital.dataset["test"]),
        }
        for name, hospital in hospitals.items()
    }
    evaluations = {name: [] for name in hospitals}

    print("Waiting for START...")
    events.wait_for("StartState")
    compile_infos = {name: retrieve_model(contract, hospital) for name, hospital in hospitals.items()}
    print("Model retrieved by every hospital. Waiting for LEARNING...")
    events.wait_for("LearningState")

    for round_number in range(1, num_rounds + 1):
        for name, hospital in hospitals.items():
            print(f"Round {round_number}/{num_rounds} - training hospital {name}")
            metrics = train_and_submit(
                contract, store, hospital, datasets[name], epochs, compile_infos[name]
            )
            evaluations[name].append(metrics)

        print("Weights submitted. Waiting for the aggregated weights...")
        events.wait_for("AggregatedWeightsReady")
        if round_number < num_rounds:
            for hospital in hospitals.values():
                retrieve_aggregated_weights(contract, store, hospital)

    events.wait_for("CloseState")
    print("The contract has been CLOSED")
    print_summary(evaluations)


if __name__ == "__main__":
    main()
