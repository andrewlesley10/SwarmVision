"""Local training of one hospital for one round, shared by both run modes."""
import time

import tensorflow as tf

from swarmvision import settings
from swarmvision.model import compile_arguments


class StepLogger(tf.keras.callbacks.Callback):
    """Print the running training metrics every few steps, one plain line each.

    Keras' own progress bar redraws one line in place, which is unreadable in a log.
    """

    def __init__(self, every=settings.LOG_EVERY_STEPS):
        super().__init__()
        self.every = every

    def on_train_batch_end(self, batch, logs=None):
        step, total = batch + 1, self.params.get("steps")
        if step % self.every and step != total:
            return
        metrics = " - ".join(f"{key}: {value:.4f}" for key, value in (logs or {}).items())
        print(f"  step {step}/{total or '?'} - {metrics}")


class Heartbeat(tf.keras.callbacks.Callback):
    """Call `beat` at most every `interval` seconds while training."""

    def __init__(self, beat, interval=settings.HEARTBEAT_SECONDS):
        super().__init__()
        self._beat = beat
        self._interval = interval
        self._last = time.time()

    def on_train_batch_end(self, batch, logs=None):
        if time.time() - self._last >= self._interval:
            self._last = time.time()
            self._beat()


class ProximalStep(tf.keras.callbacks.Callback):
    """FedProx: keep local training close to the global model.

    FedProx adds mu/2 * ||w - w_global||^2 to the loss. Its gradient, mu * (w - w_global),
    is applied here as a separate step after each batch, with the optimiser's
    current learning rate.
    """

    def __init__(self, mu):
        super().__init__()
        self.mu = mu
        self._reference = None

    def on_train_begin(self, logs=None):
        # The model holds the global weights when a round starts.
        self._reference = [tf.constant(variable) for variable in self.model.trainable_variables]

    def on_train_batch_end(self, batch, logs=None):
        step = float(tf.keras.backend.get_value(self.model.optimizer.learning_rate)) * self.mu
        for variable, reference in zip(self.model.trainable_variables, self._reference):
            variable.assign_sub(step * (variable - reference))


def train_one_round(model, datasets, epochs, compile_info, extra_callbacks=(), proximal_mu=None):
    """Train `model` on a hospital's data and return its metrics on its own test set."""
    if proximal_mu is None:
        proximal_mu = float(settings.read_run_config()["proximal_mu"])
    # Compile again every round. This keeps the weights and gives a fresh optimiser,
    # so the learning rate lowered in one round does not carry over to the next.
    model.compile(**compile_arguments(compile_info))

    # Validation AUC, not loss: the validation images are mostly OSCC, and AUC does
    # not depend on the class mix.
    callbacks = [
        tf.keras.callbacks.EarlyStopping(
            monitor="val_auc", mode="max", patience=3, restore_best_weights=True, verbose=1
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_auc", mode="max", factor=0.5, patience=2, min_lr=1e-6, verbose=1
        ),
        *extra_callbacks,
    ]
    if proximal_mu > 0:
        callbacks.append(ProximalStep(proximal_mu))
    if settings.LOG_EVERY_STEPS:
        callbacks.append(StepLogger())

    model.fit(
        datasets["train"],
        validation_data=datasets["val"],
        epochs=epochs,
        callbacks=callbacks,
        verbose=2,
    )
    metrics = model.evaluate(datasets["test"], verbose=0)
    return dict(zip(model.metrics_names, metrics))
