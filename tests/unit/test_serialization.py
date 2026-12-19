import numpy as np

from swarmvision.serialization import decode_weights, encode_weights


def test_round_trip_preserves_shapes_and_values():
    weights = [
        np.arange(12, dtype=np.float32).reshape(3, 4),
        np.array([0.5, -1.25], dtype=np.float32),
    ]
    decoded = decode_weights(encode_weights(weights))

    assert len(decoded) == len(weights)
    for original, restored in zip(weights, decoded):
        assert restored.dtype == np.float32
        np.testing.assert_array_equal(original, restored)
