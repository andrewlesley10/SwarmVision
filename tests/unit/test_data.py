from collections import Counter

import pytest

from swarmvision import settings
from swarmvision.data import limit_training_pool, scan_dataset, split_between_hospitals
from swarmvision.hospital import Hospital


@pytest.fixture
def dataset_root(tmp_path):
    for split, count in (("train", 60), ("val", 20), ("test", 20)):
        for label in settings.LABELS:
            folder = tmp_path / split / label
            folder.mkdir(parents=True)
            for i in range(count):
                (folder / f"{label}_{i}.jpg").touch()
    return tmp_path


def test_scan_keeps_the_on_disk_split_and_labels(dataset_root):
    pools = scan_dataset(dataset_root)
    assert {split: len(samples) for split, samples in pools.items()} == {
        "train": 120,
        "val": 40,
        "test": 40,
    }
    for split, samples in pools.items():
        assert Counter(label for _, label in samples) == {0: len(samples) // 2, 1: len(samples) // 2}
        for path, label in samples:
            assert path.startswith(split)
            assert settings.LABELS[label] in path


def test_limit_caps_training_only_and_keeps_classes_balanced(dataset_root):
    pools = limit_training_pool(scan_dataset(dataset_root), 50)
    assert Counter(label for _, label in pools["train"]) == {0: 25, 1: 25}
    assert len(pools["val"]) == 40
    assert len(pools["test"]) == 40


def test_hospitals_share_all_samples_without_overlap(dataset_root):
    pools = scan_dataset(dataset_root)
    hospitals = split_between_hospitals(pools)

    assert list(hospitals) == list(settings.HOSPITAL_SPLIT)
    assigned = [
        path
        for hospital in hospitals.values()
        for samples in hospital.dataset.values()
        for path, _ in samples
    ]
    assert len(assigned) == len(set(assigned)) == 200

    alpha = hospitals["Alpha"].dataset
    assert {split: len(samples) for split, samples in alpha.items()} == {
        "train": 60,
        "val": 20,
        "test": 20,
    }


def test_no_image_leaves_its_on_disk_split(dataset_root):
    hospitals = split_between_hospitals(scan_dataset(dataset_root))
    for hospital in hospitals.values():
        for split, samples in hospital.dataset.items():
            assert all(path.startswith(split) for path, _ in samples)


def test_every_hospital_gets_both_classes_in_every_split(dataset_root):
    hospitals = split_between_hospitals(scan_dataset(dataset_root))
    for hospital in hospitals.values():
        for samples in hospital.dataset.values():
            assert {label for _, label in samples} == {0, 1}


def test_hospital_survives_a_save_and_load():
    hospital = Hospital("Alpha", {"train": [("train/OSCC/a.jpg", 1)], "val": [], "test": []}, "0xabc")
    restored = Hospital.from_dict("Alpha", hospital.to_dict())
    assert restored == hospital


def test_skewed_split_gives_hospitals_different_class_mixes(dataset_root):
    pools = scan_dataset(dataset_root)
    hospitals = split_between_hospitals(pools, train_shares=settings.SKEWED_TRAIN_SHARES)

    def normal_share(name, split):
        labels = [label for _, label in hospitals[name].dataset[split]]
        return labels.count(0) / len(labels)

    assert normal_share("Alpha", "train") > 0.6
    assert normal_share("Gamma", "train") < 0.3
    # Every image is still used exactly once, and the test sets stay evenly mixed.
    used = [s for h in hospitals.values() for s in h.dataset["train"]]
    assert sorted(used) == sorted(pools["train"])
    for name in hospitals:
        assert normal_share(name, "test") == 0.5


def test_dataset_limit_comes_from_the_run_configuration(monkeypatch):
    monkeypatch.setattr(settings, "ENV_DATASET_LIMIT", None)
    assert settings.dataset_limit({"dataset_limit": 240}) == 240
    assert settings.dataset_limit({"dataset_limit": 0}) is None
    assert settings.dataset_limit({}) is None


def test_environment_variable_overrides_the_configured_limit(monkeypatch):
    monkeypatch.setattr(settings, "ENV_DATASET_LIMIT", 480)
    assert settings.dataset_limit({"dataset_limit": 240}) == 480
    assert settings.dataset_limit({"dataset_limit": 0}) == 480
