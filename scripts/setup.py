"""Prepare a simulation: split the data, deploy the contract, register hospitals.

    python -m scripts.setup
"""
from brownie import accounts

from scripts.deploy import deploy_federated_learning
from swarmvision.chain import connect, get_manager_account
from swarmvision.data import create_hospitals, save_simulation_state


def main():
    # 1) Split the dataset between the hospitals.
    hospitals = create_hospitals()
    for name, hospital in hospitals.items():
        sizes = {split: len(samples) for split, samples in hospital.dataset.items()}
        print(f"Hospital {name}: {sizes}")
    print("[1] Hospitals created")

    # 2) Deploy the contract.
    connect()
    contract = deploy_federated_learning()
    manager = get_manager_account()
    print(f"[2] Contract deployed, manager is {manager}")

    # 3) Give each hospital a local account (account 0 is the manager).
    for index, hospital in enumerate(hospitals.values(), start=1):
        hospital.address = accounts[index].address
        print(f"Hospital {hospital.name} -> {hospital.address}")
    print("[3] Addresses assigned")

    # 4) Open the contract and authorise the hospitals as collaborators.
    contract.open({"from": manager})
    for hospital in hospitals.values():
        contract.add_collaborator(hospital.address, {"from": manager})
    print("[4] Contract opened and collaborators authorised")

    save_simulation_state(hospitals, contract.address, contract.tx.block_number)
    print("[5] Simulation state saved")


if __name__ == "__main__":
    main()
