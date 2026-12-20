"""Prepare a simulation: split the data, deploy the contract, register hospitals.

The run configuration's "mode" decides which contract is deployed: the
manager-coordinated one or the swarm learning one.

    python -m scripts.setup
"""
import shutil

from brownie import accounts

from scripts.deploy import deploy_federated_learning
from swarmvision import settings
from swarmvision.chain import connect, get_manager_account
from swarmvision.data import create_hospitals, save_simulation_state
from swarmvision.model import create_model, encode_compile_info, encode_model
from swarmvision.storage import new_key, save_keys


def deploy_with_manager(hospitals):
    contract = deploy_federated_learning()
    manager = get_manager_account()
    print(f"[3] Contract deployed, manager is {manager}")

    contract.open({"from": manager})
    for hospital in hospitals.values():
        contract.add_collaborator(hospital.address, {"from": manager})
    print("[4] Contract opened and collaborators authorised")
    return contract


def deploy_swarm(hospitals, run_config):
    """Deploy the swarm contract with its peers, model and rules fixed for good.

    The deploying account gets no rights: after this the hospitals run the rounds.
    """
    contract = connect().SwarmLearning.deploy(
        [hospital.address for hospital in hospitals.values()],
        int(run_config["rounds"]),
        int(run_config["grace_seconds"]),
        int(run_config["round_seconds"]),
        encode_model(create_model()),
        encode_compile_info(),
        {"from": get_manager_account()},
    )
    print(f"[3] Swarm contract deployed to {contract.address}")
    print(
        f"[4] {len(hospitals)} peers registered, {contract.quorum()} must agree, "
        f"silent peers are waited for {contract.graceSeconds()} s, "
        f"a round stays open for at most {contract.roundSeconds()} s"
    )
    if run_config["encrypt_weights"]:
        # Simulation of a key exchange: every hospital receives its own copy.
        save_keys(new_key(), hospitals)
        print("    Weights on IPFS will be encrypted; each hospital holds a copy of the key")
    return contract


def main():
    run_config = settings.read_run_config()
    mode = run_config["mode"]
    if mode not in settings.MODES:
        raise SystemExit(f"Unknown mode '{mode}'. Choose from {settings.MODES}.")

    # 1) Split the dataset between the hospitals.
    hospitals = create_hospitals()
    for name, hospital in hospitals.items():
        sizes = {split: len(samples) for split, samples in hospital.dataset.items()}
        print(f"Hospital {name}: {sizes}")
    print(f"[1] Hospitals created ({mode} mode, {run_config['split']} split)")

    # 2) Give each hospital a local account (account 0 only deploys).
    connect()
    for index, hospital in enumerate(hospitals.values(), start=1):
        hospital.address = accounts[index].address
        print(f"Hospital {hospital.name} -> {hospital.address}")
    print("[2] Addresses assigned")

    # 3, 4) Deploy the contract and register the hospitals.
    contract = deploy_swarm(hospitals, run_config) if mode == "swarm" else deploy_with_manager(hospitals)

    shutil.rmtree(settings.NODE_REPORTS_DIR, ignore_errors=True)
    if mode != "swarm" or not run_config["encrypt_weights"]:
        shutil.rmtree(settings.KEYS_DIR, ignore_errors=True)
    save_simulation_state(hospitals, contract.address, contract.tx.block_number, mode)
    print("[5] Simulation state saved")


if __name__ == "__main__":
    main()
