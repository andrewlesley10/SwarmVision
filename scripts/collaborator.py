"""Collaborators: every hospital trains locally and submits its weights each round.

All hospitals are simulated in this one process, one after the other.

    python -m scripts.collaborator
"""
import tensorflow as tf

from swarmvision import settings
from swarmvision.chain import EventCursor, load_contract
from swarmvision.data import load_simulation_state, make_dataset
from swarmvision.model import compile_arguments, decode_compile_info, decode_model, set_reproducibility
from swarmvision.storage import WeightStore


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


class StepLogger(tf.keras.callbacks.Callback):
    """Print the running training metrics every few steps, one plain line each.

    Keras' own progress bar redraws one line in place, which is unreadable in a log.
    """

    def __init__(self, every=settings.LOG_EVERY_STEPS):
        super().__init__()
        self.every = every

    def on_train_batch_end(self, batch, logs=None):
        step, total = batch + 1, self.params.get("steps")
        if step % self.every and step != total:
            return
        metrics = " - ".join(f"{key}: {value:.4f}" for key, value in (logs or {}).items())
        print(f"  step {step}/{total or '?'} - {metrics}")


def train_and_submit(contract, store, hospital, datasets, epochs, compile_info):
    """One local training round, then publish the weights hash on chain."""
    # Compile again every round. This keeps the weights and gives a fresh optimiser,
    # so the learning rate lowered in one round does not carry over to the next.
    hospital.model.compile(**compile_arguments(compile_info))

    # Validation AUC, not loss: the validation images are mostly OSCC, and AUC does
    # not depend on the class mix.
    callbacks = [
        tf.keras.callbacks.EarlyStopping(
            monitor="val_auc", mode="max", patience=3, restore_best_weights=True, verbose=1
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_auc", mode="max", factor=0.5, patience=2, min_lr=1e-6, verbose=1
        ),
    ]
    if settings.LOG_EVERY_STEPS:
        callbacks.append(StepLogger())
    hospital.model.fit(
        datasets["train"],
        validation_data=datasets["val"],
        epochs=epochs,
        callbacks=callbacks,
        verbose=2,
    )
    metrics = hospital.model.evaluate(datasets["test"], verbose=0)

    weights_hash = store.put(hospital.model.get_weights())
    contract.send_weights(weights_hash, {"from": hospital.address})
    return dict(zip(hospital.model.metrics_names, metrics))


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
