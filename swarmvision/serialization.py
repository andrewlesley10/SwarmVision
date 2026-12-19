"""Convert model weights to and from the bytes stored on IPFS."""
import json

import numpy as np


def encode_weights(weights):
    """List of numpy arrays -> UTF-8 JSON bytes."""
    return json.dumps([layer.tolist() for layer in weights]).encode("utf-8")


def decode_weights(encoded):
    """UTF-8 JSON bytes -> list of float32 numpy arrays."""
    return [np.array(layer, dtype=np.float32) for layer in json.loads(encoded.decode("utf-8"))]
