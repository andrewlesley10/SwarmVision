"""Follow a run's progress by reading the manager's and hospitals' output."""
import re

ROUND_START = re.compile(r"^FL ROUND (\d+)/(\d+)")
HOSPITAL_TRAINING = re.compile(r"^Round (\d+)/(\d+) - training hospital (\w+)")
EPOCH = re.compile(r"^Epoch (\d+)/(\d+)")
EPOCH_METRICS = re.compile(
    r"loss: ([\d.]+) - accuracy: ([\d.]+).*val_loss: ([\d.]+) - val_accuracy: ([\d.]+)"
)


class RunProgress:
    def __init__(self):
        self.reset()

    def reset(self):
        self.current_round = 0
        self.completed_rounds = 0
        self.manager_phase = "idle"
        self.hospitals = {}
        self.default_phase = "registered"
        self._active = None

    def _hospital(self, name):
        return self.hospitals.setdefault(
            name, {"phase": self.default_phase, "round": 0, "epoch": 0, "epochs": 0, "metrics": None}
        )

    def _set_all(self, phase):
        self.default_phase = phase
        for hospital in self.hospitals.values():
            hospital["phase"] = phase

    def on_manager_line(self, line):
        match = ROUND_START.match(line)
        if match:
            self.current_round = int(match.group(1))
            self.manager_phase = "waiting for weights"
        elif line.startswith("State: START"):
            self.manager_phase = "publishing model"
        elif line.startswith("State: LEARNING"):
            self.manager_phase = "learning"
        elif line.startswith("Global Model Update Complete"):
            self.completed_rounds = self.current_round
            self.manager_phase = "aggregated"
        elif line.startswith("State: CLOSE"):
            self.manager_phase = "closed"

    def on_collaborator_line(self, line):
        match = HOSPITAL_TRAINING.match(line)
        if match:
            if self._active and self._active != match.group(3):
                self._hospital(self._active)["phase"] = "submitted"
            self._active = match.group(3)
            current_round = int(match.group(1))
            for other in self.hospitals.values():
                if other["round"] < current_round:
                    other["phase"] = "waiting"  # still to train in this round
            self.default_phase = "waiting"
            hospital = self._hospital(self._active)
            hospital.update(phase="training", round=current_round, epoch=0)
            return
        if line.startswith("Waiting for START"):
            self._set_all("joined")
        elif line.startswith("Model retrieved"):
            self._set_all("model received")
        elif line.startswith("Weights submitted"):
            self._active = None
            self._set_all("submitted")
        elif line.startswith("The contract has been CLOSED"):
            self._set_all("finished")
        elif self._active:
            hospital = self._hospital(self._active)
            match = EPOCH.match(line)
            if match:
                hospital.update(epoch=int(match.group(1)), epochs=int(match.group(2)))
                return
            match = EPOCH_METRICS.search(line)
            if match:
                loss, accuracy, val_loss, val_accuracy = map(float, match.groups())
                hospital["metrics"] = {
                    "loss": loss,
                    "accuracy": accuracy,
                    "val_loss": val_loss,
                    "val_accuracy": val_accuracy,
                }


NODE_ROUND = re.compile(r"^Round (\d+)/(\d+) (?:- )?(.*)")
NODE_PHASES = (
    ("training", "training"),
    ("weights submitted", "submitted"),
    ("waiting for the other hospitals", "submitted"),
    ("closing submissions", "submitted"),
    ("merging", "merging"),
    ("voted", "voted"),
    ("waiting for the votes", "voted"),
    ("finalised", "synced"),
)


class SwarmProgress:
    """Progress of a swarm run, read from the output of the hospitals' nodes."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.current_round = 0
        self.completed_rounds = 0
        self.finished = False
        self.default_phase = "registered"
        self.hospitals = {}

    def _hospital(self, name):
        return self.hospitals.setdefault(
            name, {"phase": self.default_phase, "round": 0, "epoch": 0, "epochs": 0, "metrics": None}
        )

    def on_node_line(self, name, line):
        hospital = self._hospital(name)
        if line.startswith("Node "):
            hospital["phase"] = "ready"
        elif line.startswith("Missed round"):
            hospital["phase"] = "rejoining"
        elif line.startswith("Swarm learning finished"):
            hospital["phase"] = "finished"
            self.finished = True
        elif NODE_ROUND.match(line):
            round_number, _, rest = NODE_ROUND.match(line).groups()
            round_number = int(round_number)
            for text, phase in NODE_PHASES:
                if rest.startswith(text):
                    hospital["phase"] = phase
                    break
            if hospital["phase"] == "synced":
                self.completed_rounds = max(self.completed_rounds, round_number)
            else:
                hospital["round"] = round_number
                self.current_round = max(self.current_round, round_number)
                if hospital["phase"] == "training" and rest.startswith("training"):
                    hospital["epoch"] = 0
        elif hospital["phase"] == "training":
            match = EPOCH.match(line)
            if match:
                hospital.update(epoch=int(match.group(1)), epochs=int(match.group(2)))
                return
            match = EPOCH_METRICS.search(line)
            if match:
                loss, accuracy, val_loss, val_accuracy = map(float, match.groups())
                hospital["metrics"] = {
                    "loss": loss,
                    "accuracy": accuracy,
                    "val_loss": val_loss,
                    "val_accuracy": val_accuracy,
                }
