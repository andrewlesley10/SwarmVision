"""Manager: publishes the model, then aggregates the hospitals' weights each round.

    python -m scripts.manager
"""
from swarmvision import settings
from swarmvision.aggregation import aggregate
from swarmvision.chain import EventCursor, get_manager_account, load_contract
from swarmvision.data import load_simulation_state, make_dataset, pooled_samples
from swarmvision.evaluation import evaluate_global_model, format_round, save_round_reports
from swarmvision.model import (
    compile_arguments,
    create_model,
    encode_compile_info,
    encode_model,
    set_reproducibility,
)
from swarmvision.storage import WeightStore


def collect_weights(contract, manager, store):
    """Download every hospital's weights for the current round from IPFS."""
    return {
        address: store.get(contract.retrieve_weights(address, {"from": manager}))
        for address in contract.get_collaborators({"from": manager})
    }


def main():
    set_reproducibility()
    run_config = settings.read_run_config()
    num_rounds = int(run_config["rounds"])
    strategy = run_config["aggregation"]

    hospitals, contract_info = load_simulation_state()
    contract = load_contract(contract_info["address"])
    events = EventCursor(contract, from_block=contract_info["deploy_block"])
    manager = get_manager_account()
    store = WeightStore()

    # Simulation only: the manager evaluates the global model on the pooled
    # test data and tunes the decision threshold on the pooled validation data.
    # In production it would never see the hospitals' data.
    model = create_model()
    model.compile(**compile_arguments())
    test_dataset = make_dataset(pooled_samples(hospitals, "test"))
    val_dataset = make_dataset(pooled_samples(hospitals, "val"))
    model.summary()

    # Publish the model and compile information, then start.
    contract.send_model(encode_model(model), {"from": manager})
    contract.send_compile_info(encode_compile_info(), {"from": manager})
    contract.start({"from": manager})
    print("State: START - waiting for the collaborators to retrieve the model")

    events.wait_for_all_collaborators("retrieve_model")
    events.wait_for_all_collaborators("retrieve_compile_info")

    contract.learning({"from": manager})
    print("State: LEARNING")

    reports = []
    save_round_reports(reports)
    for round_number in range(1, num_rounds + 1):
        print(f"FL ROUND {round_number}/{num_rounds} - waiting for weights...")
        events.wait_for_all_collaborators("send_weights")
        contract.reset_weights({"from": manager})

        hospitals_weights = collect_weights(contract, manager, store)
        aggregated = aggregate(hospitals_weights, strategy)
        contract.send_aggregated_weights(store.put(aggregated), {"from": manager})

        model.set_weights(aggregated)
        report = evaluate_global_model(model, test_dataset, round_number, val_dataset)
        reports.append(report)
        save_round_reports(reports)
        print(format_round(report))
        print("*" * 60)

    contract.close({"from": manager})
    print("State: CLOSE - federated learning finished")


if __name__ == "__main__":
    main()
