import numpy as np
import pytest

from swarmvision.aggregation import aggregate, fedavg, similarity_factors, similarity_weighted


def weights(value):
    return [np.full((2, 2), value, dtype=np.float32), np.full((3,), value, dtype=np.float32)]


def test_fedavg_is_the_plain_mean():
    result = fedavg({"a": weights(1.0), "b": weights(3.0)})
    for layer in result:
        np.testing.assert_allclose(layer, 2.0)


@pytest.mark.parametrize("per_layer", [False, True])
def test_similarity_factors_sum_to_one(per_layer):
    factors = similarity_factors(
        {"a": weights(1.0), "b": weights(1.1), "c": weights(5.0)}, per_layer=per_layer
    )
    np.testing.assert_allclose(sum(factors.values()), 1.0, rtol=1e-6)


def test_similarity_down_weights_the_outlier():
    factors = similarity_factors({"a": weights(1.0), "b": weights(1.1), "c": weights(5.0)})
    assert factors["c"] < factors["a"]
    assert factors["c"] < factors["b"]


def test_similarity_equals_fedavg_for_identical_weights():
    hospitals = {"a": weights(2.0), "b": weights(2.0)}
    for layer in similarity_weighted(hospitals):
        np.testing.assert_allclose(layer, 2.0, rtol=1e-6)


def test_unknown_strategy_is_rejected():
    with pytest.raises(ValueError):
        aggregate({"a": weights(1.0)}, "no-such-strategy")


def test_median_ignores_one_extreme_hospital():
    from swarmvision.aggregation import aggregate

    weights = {
        "a": [np.array([1.0, 2.0], dtype=np.float32)],
        "b": [np.array([1.2, 2.2], dtype=np.float32)],
        "c": [np.array([900.0, -900.0], dtype=np.float32)],
    }
    merged = aggregate(weights, "median")
    assert np.allclose(merged[0], [1.2, 2.0])
    assert merged[0].dtype == np.float32


def test_merge_is_identical_for_every_hospital():
    """Swarm learning relies on this: the same inputs give the same bytes."""
    from swarmvision.aggregation import STRATEGIES, aggregate
    from swarmvision.serialization import encode_weights

    rng = np.random.default_rng(0)
    weights = {name: [rng.normal(size=(4, 3)).astype(np.float32)] for name in ("a", "b", "c")}
    for strategy in STRATEGIES:
        first = encode_weights(aggregate(dict(weights), strategy))
        second = encode_weights(aggregate(dict(weights), strategy))
        assert first == second
