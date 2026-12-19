"""A hospital taking part in the simulation."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# One sample: (image path relative to the dataset root, class index).
Sample = Tuple[str, int]


@dataclass
class Hospital:
    name: str
    # Keys are "train", "val" and "test".
    dataset: Dict[str, List[Sample]]
    address: Optional[str] = None

    # Set while training; never written to disk.
    model: object = field(default=None, repr=False, compare=False)

    def to_dict(self):
        return {
            "address": self.address,
            "dataset": {split: [list(s) for s in samples] for split, samples in self.dataset.items()},
        }

    @classmethod
    def from_dict(cls, name, data):
        dataset = {
            split: [(path, int(label)) for path, label in samples]
            for split, samples in data["dataset"].items()
        }
        return cls(name=name, dataset=dataset, address=data.get("address"))
