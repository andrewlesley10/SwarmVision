"""Strategies for combining the hospitals' weights into one global model.

Every strategy takes `{hospital id: [layer arrays]}` and returns one list of
layer arrays.
"""
import numpy as np

EPSILON = 1e-5


def fedavg(hospitals_weights):
    """Plain average: every hospital counts equally."""
    all_weights = list(hospitals_weights.values())
    return [sum(layers) / len(all_weights) for layers in zip(*all_weights)]


def _distances_from_mean(hospitals_weights):
    """Frobenius distance of each hospital's layers from the layer means."""
    mean = fedavg(hospitals_weights)
    return {
        key: np.array([np.linalg.norm(w - m) for w, m in zip(weights, mean)])
        for key, weights in hospitals_weights.items()
    }


def similarity_factors(hospitals_weights, per_layer=False):
    """Contribution of each hospital, larger the closer it is to the mean.

    With `per_layer=False` each hospital gets one factor; with `per_layer=True`
    it gets one factor per layer. Factors sum to 1 across hospitals.
    """
    distances = _distances_from_mean(hospitals_weights)
    if not per_layer:
        distances = {key: d.sum() for key, d in distances.items()}
    closeness = {key: 1.0 / (d + EPSILON) for key, d in distances.items()}
    total = sum(closeness.values())
    return {key: c / total for key, c in closeness.items()}


def similarity_weighted(hospitals_weights, per_layer=False):
    """Weighted average that down-weights hospitals far from the mean."""
    factors = similarity_factors(hospitals_weights, per_layer=per_layer)
    aggregated = []
    for layer_index, layers in enumerate(zip(*hospitals_weights.values())):
        layer = 0
        for key, weights in zip(hospitals_weights, layers):
            factor = factors[key][layer_index] if per_layer else factors[key]
            layer = layer + factor * weights
        aggregated.append(np.asarray(layer, dtype=np.float32))
    return aggregated


def median(hospitals_weights):
    """Value-by-value median: one hospital with extreme weights cannot move the result.

    With two hospitals this is the same as the plain average.
    """
    return [
        np.median(np.stack(layers), axis=0).astype(np.float32)
        for layers in zip(*hospitals_weights.values())
    ]


STRATEGIES = {
    "fedavg": fedavg,
    "median": median,
    "similarity": similarity_weighted,
    "similarity_per_layer": lambda weights: similarity_weighted(weights, per_layer=True),
}


def aggregate(hospitals_weights, strategy="fedavg"):
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown aggregation '{strategy}'. Choose from {sorted(STRATEGIES)}.")
    return STRATEGIES[strategy](hospitals_weights)
