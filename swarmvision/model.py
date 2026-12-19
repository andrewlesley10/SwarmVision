"""The CNN classifier shared by the manager and every hospital."""
import json
import os
import random

import numpy as np

from swarmvision import settings


def set_reproducibility(seed=settings.RANDOM_SEED):
    import tensorflow as tf

    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    tf.keras.utils.set_random_seed(seed)


def create_model(input_shape=None, num_classes=settings.NUM_CLASSES):
    from tensorflow.keras import Model, layers

    set_reproducibility()
    input_shape = input_shape or (settings.HEIGHT, settings.WIDTH, settings.DEPTH)

    inputs = layers.Input(shape=input_shape)
    x = inputs
    for filters in (32, 64, 128):
        x = layers.Conv2D(filters, 3, activation="relu", padding="same")(x)
        x = layers.BatchNormalization()(x)
        x = layers.MaxPooling2D(2)(x)

    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dense(256, activation="relu")(x)
    x = layers.Dropout(0.5)(x)
    outputs = layers.Dense(num_classes, activation="sigmoid")(x)
    return Model(inputs=inputs, outputs=outputs)


def encode_model(model):
    """Model architecture as UTF-8 JSON bytes, for storage on chain."""
    return model.to_json().encode("utf-8")


def decode_model(encoded):
    from tensorflow.keras.models import model_from_json

    return model_from_json(encoded.decode("utf-8"))


def encode_compile_info(compile_info=None):
    return json.dumps(compile_info or settings.COMPILE_INFO).encode("utf-8")


def decode_compile_info(encoded):
    return json.loads(encoded.decode("utf-8"))


def compile_arguments(compile_info=None):
    """Arguments for `model.compile`, built from the compile information.

    The AUC metric gets a fixed name, so callbacks can always monitor "val_auc".
    Compiling again with these arguments also gives the model a fresh optimiser.
    """
    import tensorflow as tf

    arguments = dict(compile_info or settings.COMPILE_INFO)
    arguments["metrics"] = [
        tf.keras.metrics.AUC(name="auc") if metric == "AUC" else metric
        for metric in arguments.get("metrics", [])
    ]
    return arguments
