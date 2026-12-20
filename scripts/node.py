"""One swarm learning peer: a hospital that trains, merges and votes on its own.

Start one per hospital. There is no manager: the contract decides when a round
is complete, and the hospitals agree on the merged model by voting on its hash.

    python -m scripts.node Alpha
"""
import json
import re
import sys
import time

from swarmvision import settings
from swarmvision.aggregation import aggregate
from swarmvision.chain import load_swarm_contract
from swarmvision.data import load_simulation_state, make_dataset
from swarmvision.evaluation import evaluate_global_model
from swarmvision.model import compile_arguments, decode_compile_info, decode_model, set_reproducibility
from swarmvision.storage import WeightStore, load_key
from swarmvision.training import Heartbeat, train_one_round

SUBMIT, MERGE, DONE = 0, 1, 2
POLL_SECONDS = 2.0
# A fixed limit, not an estimate: the cost of a call depends on what the other
# hospitals did just before it (the vote that finalises a round costs more).
GAS_LIMIT = 1_500_000
REVERT_REASON = re.compile(r"'([^']+)'")


class Node:
    def __init__(self, name):
        hospitals, contract_info = load_simulation_state()
        if contract_info.get("mode") != "swarm":
            raise SystemExit('The deployed contract is not a swarm contract. Set "mode": "swarm" and run setup.')
        if name not in hospitals:
            raise SystemExit(f"Unknown hospital '{name}'. Choose from {', '.join(hospitals)}.")

        self.name = name
        self.hospital = hospitals[name]
        self.sender = {"from": self.hospital.address, "gas_limit": GAS_LIMIT}
        self.contract = load_swarm_contract(contract_info["address"])
        self.store = WeightStore(key=load_key(name))

        run_config = settings.read_run_config()
        self.epochs = int(run_config["epochs"])
        self.strategy = run_config["aggregation"]

        self.model = decode_model(bytes(self.contract.model()))
        self.compile_info = decode_compile_info(bytes(self.contract.compileInfo()))
        self.model.compile(**compile_arguments(self.compile_info))
        self.datasets = {
            "train": make_dataset(self.hospital.dataset["train"], training=True),
            "val": make_dataset(self.hospital.dataset["val"]),
            "test": make_dataset(self.hospital.dataset["test"]),
        }
        self.synced_round = 0  # last finalised round whose global model is loaded
        self.reports = self.load_reports()  # kept when a node is started again
        self._waiting_for = None
        self._voted = None  # (round, attempt) of this node's last vote

    # --------------------------------------------------------------- helpers

    def say(self, message):
        print(message, flush=True)

    def wait(self, reason):
        """Sleep one poll interval, announcing what is being waited for only once."""
        if reason != self._waiting_for:
            self._waiting_for = reason
            self.say(reason)
        time.sleep(POLL_SECONDS)

    def send(self, description, function, *arguments):
        """Send a transaction. Another peer may have got there first; that is fine."""
        try:
            function(*arguments, self.sender)
            return True
        except Exception as error:  # the contract refused: the round has moved on
            reason = REVERT_REASON.search(str(error))
            reason = reason.group(1) if reason else getattr(error, "revert_msg", None) or "reverted"
            if "not being merged" in reason or "Submissions are closed" in reason:
                self.say(f"{description} came too late: the other hospitals had already moved on.")
            else:
                self.say(f"{description} was not accepted: {reason}. Checking the round again.")
            return False

    def heartbeat(self):
        try:
            self.contract.heartbeat(self.sender)
        except Exception:
            pass  # a missed heartbeat only matters if many are missed

    def load_reports(self):
        path = settings.NODE_REPORTS_DIR / f"{self.name}.json"
        if not path.exists():
            return []
        with open(path) as f:
            return json.load(f)

    def save_reports(self):
        settings.NODE_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        with open(settings.NODE_REPORTS_DIR / f"{self.name}.json", "w") as f:
            json.dump(self.reports, f, indent=2)

    # ----------------------------------------------------------------- steps

    def sync(self, finalised, total):
        """Load the latest agreed global model and score it on this hospital's own data."""
        if finalised > self.synced_round + 1 and self.synced_round:
            self.say(f"Missed round {finalised - 1} - rejoining from the latest global model")
        global_hash = self.contract.globalModel(finalised)
        self.model.set_weights(self.store.get(global_hash))
        report = evaluate_global_model(self.model, self.datasets["test"], finalised, self.datasets["val"])
        self.reports = [r for r in self.reports if r["round"] != finalised] + [report]
        self.save_reports()
        self.synced_round = finalised
        metrics = report["metrics"]
        self.say(
            f"Round {finalised}/{total} finalised - global model {global_hash} on own test set: "
            f"loss: {metrics['loss']:.4f} - Accuracy: {metrics['accuracy']:.4f} - "
            f"balanced accuracy {metrics['balanced_accuracy']:.4f} - AUC: {metrics['auc']:.4f}"
        )

    def train_and_submit(self, round_number, total):
        self.say(f"Round {round_number}/{total} - training")
        self.heartbeat()
        train_one_round(
            self.model, self.datasets, self.epochs, self.compile_info, [Heartbeat(self.heartbeat)]
        )
        weights_hash = self.store.put(self.model.get_weights()).decode("utf-8")

        current_round, phase = self.contract.status()[:2]
        if (current_round, phase) != (round_number, SUBMIT):
            self.say(f"Missed round {round_number} - the other hospitals went on without this one")
            return
        if self.send(f"Round {round_number} weights", self.contract.submitWeights, weights_hash):
            self.say(f"Round {round_number}/{total} - weights submitted: {weights_hash}")

    def merge_and_vote(self, round_number, total):
        """Merge the accepted weights and vote for the hash of the result.

        Every hospital reads the same list in the same order, so the merged
        model, and therefore its IPFS hash, is the same for all honest hospitals.
        """
        count = self.contract.acceptedCount(round_number)
        accepted = [self.contract.acceptedWeights(round_number, index) for index in range(count)]
        self.say(f"Round {round_number}/{total} - merging {count} of {len(self.contract.getPeers())} models")
        weights = {peer: self.store.get(weights_hash) for peer, weights_hash in accepted}
        merged_hash = self.store.put(aggregate(weights, self.strategy)).decode("utf-8")

        # Merging takes a while; a majority may have finalised the round meanwhile.
        if self.contract.status()[:2] != (round_number, MERGE):
            self.say(f"Round {round_number}/{total} - already finalised by the other hospitals")
            return False
        if self.send(f"Round {round_number} vote", self.contract.submitMerged, merged_hash):
            self.say(f"Round {round_number}/{total} - voted for {merged_hash}")
            return True
        return False

    # ------------------------------------------------------------------ loop

    def run(self):
        self.say(f"Node {self.name} ready ({self.hospital.address})")
        while True:
            round_number, phase, submissions, _, total = self.contract.status()
            finalised = total if phase == DONE else round_number - 1
            if finalised > self.synced_round:
                self.sync(finalised, total)
                continue
            if phase == DONE:
                break

            address = self.hospital.address
            if phase == SUBMIT:
                if not self.contract.hasSubmitted(round_number, address):
                    self._waiting_for = None
                    self.train_and_submit(round_number, total)
                elif self.contract.canClose():
                    self.say(
                        f"Round {round_number}/{total} - closing submissions with "
                        f"{submissions} hospitals; the rest stayed silent"
                    )
                    self.send(f"Round {round_number} close", self.contract.closeSubmissions)
                else:
                    self.wait(f"Round {round_number}/{total} - waiting for the other hospitals")
            elif self._voted != (round_number, self.contract.attempt()) and not self.contract.hasVoted(address):
                self._waiting_for = None
                ballot = (round_number, self.contract.attempt())
                if self.merge_and_vote(round_number, total):
                    self._voted = ballot
            else:
                self.wait(f"Round {round_number}/{total} - waiting for the votes")

        self.say("Swarm learning finished")


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m scripts.node <hospital name>")
    set_reproducibility()
    Node(sys.argv[1]).run()


if __name__ == "__main__":
    main()
