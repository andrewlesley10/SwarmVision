"""Deploy the FederatedLearning contract.

    python -m scripts.deploy
"""
from swarmvision.chain import connect, get_manager_account


def deploy_federated_learning():
    contract = connect().FederatedLearning.deploy({"from": get_manager_account()})
    print(f"Contract deployed to {contract.address}")
    return contract


def main():
    deploy_federated_learning()


if __name__ == "__main__":
    main()
