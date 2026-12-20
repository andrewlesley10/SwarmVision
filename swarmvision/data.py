"""Dataset discovery, the split across hospitals, and the input pipeline.

Hospitals hold lists of image paths, not pixel arrays. Images are read from
disk in batches while training, so memory use does not grow with dataset size.
"""
import json
import os
import random

from swarmvision import settings
from swarmvision.hospital import Hospital


def scan_dataset(root=None, seed=settings.RANDOM_SEED):
    """Return `{split: [(relative path, label index), ...]}`, each list shuffled.

    Expects `<root>/<split>/<label>/<image>`. The on-disk split is kept as it
    is: the dataset ships augmented copies in `train` only, so re-splitting
    would put copies of training images into the validation and test sets.
    """
    root = str(root or settings.DATASET_PATH)
    pools = {}
    for split in settings.SPLITS:
        samples = []
        for label_index, label in enumerate(settings.LABELS):
            folder = os.path.join(root, split, label)
            if not os.path.isdir(folder):
                raise FileNotFoundError(f"Dataset folder not found: {folder}")
            for name in sorted(os.listdir(folder)):
                if name.lower().endswith(settings.IMAGE_EXTENSIONS):
                    samples.append((os.path.join(split, label, name), label_index))
        random.Random(seed).shuffle(samples)
        pools[split] = samples
    return pools


def limit_training_pool(pools, limit):
    """Cap the training pool at `limit` images, keeping the classes balanced."""
    if not limit or limit >= len(pools["train"]):
        return pools
    per_class = limit // len(settings.LABELS)
    capped = []
    for label_index in range(len(settings.LABELS)):
        capped += [s for s in pools["train"] if s[1] == label_index][:per_class]
    random.Random(settings.RANDOM_SEED).shuffle(capped)
    return {**pools, "train": capped}


def _share(samples, proportions):
    """Cut `samples` into consecutive shares; the last one takes the remainder."""
    shares, start = [], 0
    for position, proportion in enumerate(proportions):
        if position == len(proportions) - 1:
            shares.append(samples[start:])
        else:
            count = int(len(samples) * proportion)
            shares.append(samples[start : start + count])
            start += count
    return shares


def split_between_hospitals(pools, hospital_split=None, seed=settings.RANDOM_SEED, train_shares=None):
    """Give every hospital its share of each split.

    By default every hospital gets the same class mix. `train_shares` maps a
    class index to the share of that class's training images each hospital
    receives, which gives the hospitals different class mixes (non-IID).
    """
    hospital_split = hospital_split or settings.HOSPITAL_SPLIT
    names = list(hospital_split)
    datasets = {name: {split: [] for split in pools} for name in names}
    for split, samples in pools.items():
        for label_index in range(len(settings.LABELS)):
            of_label = [s for s in samples if s[1] == label_index]
            proportions = list(hospital_split.values())
            if train_shares and split == "train":
                proportions = list(train_shares[label_index])
            for name, share in zip(names, _share(of_label, proportions)):
                datasets[name][split] += share
    for name in names:
        for samples in datasets[name].values():
            random.Random(seed).shuffle(samples)
    return {name: Hospital(name=name, dataset=datasets[name]) for name in names}


def create_hospitals(split=None):
    """Hospitals with their data. `split` is "even" or "skewed" (default: the run configuration)."""
    split = split or settings.read_run_config()["split"]
    if split not in settings.DATA_SPLITS:
        raise ValueError(f"Unknown split '{split}'. Choose from {settings.DATA_SPLITS}.")
    pools = limit_training_pool(scan_dataset(), settings.dataset_limit())
    train_shares = settings.SKEWED_TRAIN_SHARES if split == "skewed" else None
    return split_between_hospitals(pools, train_shares=train_shares)


# ------------------------------------------------------- simulation state


def save_simulation_state(hospitals, contract_address, deploy_block, mode="manager"):
    """Persist the hospitals and the deployed contract for the other scripts."""
    state = {
        "contract": {"address": contract_address, "deploy_block": deploy_block, "mode": mode},
        "hospitals": {name: hospital.to_dict() for name, hospital in hospitals.items()},
    }
    settings.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    with open(settings.SIMULATION_STATE_PATH, "w") as f:
        json.dump(state, f)


def load_simulation_state():
    """Return (hospitals, contract info) written by `scripts/setup.py`."""
    if not settings.SIMULATION_STATE_PATH.exists():
        raise FileNotFoundError(
            f"{settings.SIMULATION_STATE_PATH} not found. Run scripts/setup.py first."
        )
    with open(settings.SIMULATION_STATE_PATH) as f:
        state = json.load(f)
    hospitals = {
        name: Hospital.from_dict(name, data) for name, data in state["hospitals"].items()
    }
    return hospitals, state["contract"]


def pooled_samples(hospitals, split):
    """One split ("val" or "test") of every hospital, used to evaluate the global model."""
    return [sample for hospital in hospitals.values() for sample in hospital.dataset[split]]


# --------------------------------------------------------- input pipeline


def augment_image(image):
    """Augmentation for H&E histopathology images, applied to one image in [0, 1].

    Tissue has no natural orientation, so flips and quarter turns are safe.
    Mild colour changes imitate staining and scanner differences between labs.
    Nothing here warps the tissue or pads the image with invented pixels.
    """
    import tensorflow as tf

    image = tf.image.random_flip_left_right(image)
    image = tf.image.random_flip_up_down(image)
    image = tf.image.rot90(image, k=tf.random.uniform([], 0, 4, dtype=tf.int32))
    image = tf.image.random_brightness(image, 0.1)
    image = tf.image.random_contrast(image, 0.8, 1.2)
    image = tf.image.random_saturation(image, 0.8, 1.2)
    image = tf.image.random_hue(image, 0.04)
    return tf.clip_by_value(image, 0.0, 1.0)


def make_dataset(samples, training=False, root=None, seed=settings.RANDOM_SEED):
    """Build a batched `tf.data.Dataset` of (image, one-hot label).

    Augmentation is applied to training images only, freshly on each epoch.
    """
    import tensorflow as tf

    root = str(root or settings.DATASET_PATH)
    paths = [os.path.join(root, path) for path, _ in samples]
    labels = [label for _, label in samples]

    def load(path, label):
        image = tf.io.decode_image(tf.io.read_file(path), channels=3, expand_animations=False)
        image = tf.image.resize(image, (settings.HEIGHT, settings.WIDTH))
        image = tf.cast(image, tf.float32) / 255.0
        image.set_shape((settings.HEIGHT, settings.WIDTH, settings.DEPTH))
        if training:
            image = augment_image(image)
        return image, tf.one_hot(label, depth=settings.NUM_CLASSES)

    dataset = tf.data.Dataset.from_tensor_slices((paths, labels))
    if training:
        dataset = dataset.shuffle(len(paths), seed=seed, reshuffle_each_iteration=True)
    dataset = dataset.map(load, num_parallel_calls=tf.data.AUTOTUNE)
    return dataset.batch(settings.BATCH_SIZE).prefetch(tf.data.AUTOTUNE)
