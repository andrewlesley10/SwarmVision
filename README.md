# SwarmVision

Blockchain-coordinated federated learning for oral cancer detection.

Hospitals jointly train one image classifier without sharing patient data. Each hospital trains on its own images and shares only model weights. An Ethereum smart contract controls the training rounds and records them, and the weights themselves are stored on IPFS with only their hash on chain.

This is a research pilot that simulates three hospitals on one machine. It is not a clinical tool.

![Dashboard overview of a finished run](docs/screenshots/overview.png)

In an eight-round run on 5,192 histopathology images, the shared model reached 87.3% accuracy and 0.943 AUC on the held-out test images. See [Results](#results).

## How it works

```mermaid
sequenceDiagram
    participant M as Manager
    participant C as Smart contract
    participant H as Hospitals (Alpha, Beta, Gamma)
    participant I as IPFS

    M->>C: open, add collaborators, publish model, start
    H->>C: retrieve model
    M->>C: learning
    loop every round
        H->>H: train on local images
        H->>I: upload weights
        H->>C: send weights hash
        C-->>M: event: every collaborator has submitted
        M->>I: download weights, aggregate, upload result
        M->>C: send aggregated weights hash
        C-->>H: event: aggregated weights ready
        H->>I: download aggregated weights
    end
    M->>C: close
```

- **Model:** a small CNN (three convolution blocks, global average pooling, dense head) on 224×224 images, built with TensorFlow.
- **Contract:** `FederatedLearning.sol` is a state machine (`CLOSE → OPEN → START → LEARNING → CLOSE`). It only lets authorised hospitals take part, accepts one submission per hospital per round, and emits an event when all of them have submitted.
- **Aggregation:** the manager averages the hospitals' weights (`fedavg`). Two similarity-weighted variants are also available in `config/fl_config.json` (`similarity`, `similarity_per_layer`).
- **Data split:** the dataset's own train, validation and test folders are kept as they are, and each hospital receives 50% / 30% / 20% of every folder with the same class mix. The dataset ships augmented copies in `train` only, so keeping the folders apart stops copies of training images from reaching the validation and test sets.
- **Augmentation:** training images get random flips, quarter turns and mild colour changes (brightness, contrast, saturation, hue) on every epoch. Validation and test images are never augmented.

## Project layout

```
contracts/      FederatedLearning.sol
swarmvision/    core package
  settings.py       paths, constants, run configuration
  data.py           dataset scan, hospital split, input pipeline
  hospital.py       hospital record
  model.py          the CNN and its encoding for the chain
  aggregation.py    weight aggregation strategies
  evaluation.py     global model metrics and round reports
  serialization.py  weights <-> bytes
  storage.py        IPFS client
  chain.py          Brownie connection, accounts, event waiting
scripts/        entry points: deploy, setup, manager, collaborator
backend/        Flask API for the dashboard (run control, progress, chain view)
frontend/       React dashboard
tests/          unit tests and contract tests
config/         fl_config.json (rounds, epochs, aggregation)
results/        saved per-round results of full runs
docs/           screenshots used in this README
runs/           archive of runs made on this machine (not versioned)
```

## Requirements

- Python 3.11 and [uv](https://docs.astral.sh/uv/)
- Node.js 18 or later
- [Ganache](https://github.com/trufflesuite/ganache) (`npm install -g ganache`)
- [IPFS (Kubo)](https://docs.ipfs.tech/install/command-line/), initialised with `ipfs init`

## Setup

```bash
make install     # virtual environment, Python and frontend dependencies
make network     # registers the local chain "fl-local" with Brownie (once per machine)
```

Download the [Histopathological Imaging Dataset for Oral Cancer](https://www.kaggle.com/datasets/ashenafifasilkebede/dataset) from Kaggle (5,192 H&E-stained images, public domain) and extract it to `data/OralCancerHistopathology/`, or point `SWARMVISION_DATA_DIR` at it:

```
data/OralCancerHistopathology/
  train/Normal/  train/OSCC/
  val/Normal/    val/OSCC/
  test/Normal/   test/OSCC/
```

The dataset is not part of the repository.

## Running

Start the two services, each in its own terminal, and leave them running:

```bash
make chain       # Ganache on port 7545
make ipfs        # IPFS daemon
```

### From the command line

```bash
make setup           # split the data, deploy the contract, register the hospitals
make manager         # terminal 1
make collaborator    # terminal 2
```

Rounds and epochs are read from `config/fl_config.json`. Per-round results are written to `runtime/all_rounds.json`. Run `make setup` again before each new run, because a contract serves one run.

For a quick check on a small sample, cap the training images in every command:

```bash
export SWARMVISION_DATASET_LIMIT=240
```

### From the dashboard

```bash
make backend     # API on http://localhost:5003
make frontend    # dashboard on http://localhost:3000
```

The dashboard has three pages:

- **Run:** the live run. The pipeline on the left walks through it: **Configure**, **Initialise network**, **Hospitals join**, **Train**. Each step unlocks when the one before it is done, and a run can be stopped at any time. Four tabs show the run:
  - **Overview:** round progress and one card per hospital with its training status.
  - **Logs:** output of the hospitals, the coordinator and the network setup, with transaction lines hidden by default.
  - **Results:** accuracy, AUC, loss and OSCC recall per round.
  - **Audit trail:** every transaction sent to the contract, with the IPFS hash of the weights.
- **History:** every run is saved when it ends or is stopped. Search by date, status or aggregation and open a run to see its overview, logs, results and audit trail again. Starting a new run clears the live view.
- **How it works:** the idea, an animated walk through one training round, the architecture and the technologies.

Saved runs live in `runs/<date>-<time>/` as JSON files (`run.json`, `state.json`, `rounds.json`, `audit.json` and `logs/`). The folder is not versioned.

| Results | Audit trail |
|---|---|
| ![Results tab](docs/screenshots/results.png) | ![Audit trail tab](docs/screenshots/audit-trail.png) |

| Logs | History |
|---|---|
| ![Logs tab](docs/screenshots/logs.png) | ![History page](docs/screenshots/history.png) |

<details>
<summary>The "How it works" page</summary>

![How it works page](docs/screenshots/how-it-works.png)

</details>

While a hospital trains, its log shows the running loss, accuracy and AUC every 10 steps and a summary line per epoch. Set `SWARMVISION_LOG_EVERY_STEPS` to change the interval, or to `0` to turn the step lines off.

After `npm run build` in `frontend/`, the API also serves the dashboard itself on http://localhost:5003.

## Tests

```bash
make test
```

This runs the unit tests (data split, aggregation, serialization, run archive) and the contract tests (state machine, access control, events) on Brownie's built-in development chain.

## Results

`results/run_8_rounds.json` holds the per-round results of a full run: 8 rounds, up to 20 epochs per round with early stopping, `fedavg`, all 5,192 images. It took 3 h 50 min on an Apple M1 with 8 GB of memory.

Global model on the pooled test set (126 images: 31 Normal, 95 OSCC):

| Round | Loss | Accuracy | AUC | OSCC recall |
|---|---|---|---|---|
| 1 | 0.656 | 75.4% | 0.645 | 100.0% |
| 2 | 0.826 | 24.6% | 0.700 | 0.0% |
| 3 | 0.842 | 24.6% | 0.707 | 0.0% |
| 4 | 0.725 | 48.4% | 0.763 | 35.8% |
| 5 | 0.307 | 88.1% | 0.938 | 96.8% |
| 6 | 0.305 | 85.7% | 0.945 | 95.8% |
| 7 | 0.302 | 87.3% | 0.944 | 95.8% |
| 8 | 0.302 | 87.3% | 0.943 | 95.8% |

Confusion matrix after round 8:

| | Predicted Normal | Predicted OSCC |
|---|---|---|
| **Normal (31)** | 19 | 12 |
| **OSCC (95)** | 4 | 91 |

How to read these numbers:

- The test set is 75% OSCC, so a model that always answers "OSCC" scores 75.4%. The model finds 96% of the OSCC images but only 61% of the Normal ones.
- With 126 test images the accuracy is uncertain by about ±6 points, so rounds 5 to 8 are not meaningfully different.
- In rounds 1 to 4 the global model predicted a single class. The cause has not been investigated.
- In this run each hospital's learning rate was halved when its validation loss stalled and was not reset between rounds, so it reached its floor by round 8 and the last rounds changed the model very little.
- Balanced accuracy (the mean of the two recalls) after round 8 is 78.5%.

This run was made before the changes described under [Class imbalance](#class-imbalance). It has not been repeated with them.

### Class imbalance

About a quarter of the original images are Normal (290 of 1,224). The dataset's `train` folder looks balanced only because it holds more augmented copies of the Normal images. The code deals with this in four ways:

- **Metrics.** Every round reports balanced accuracy, OSCC recall (sensitivity), Normal recall (specificity) and F1 next to accuracy and AUC. A model that always gives one answer scores 50% balanced accuracy.
- **Decision threshold.** After each round the cut-off between Normal and OSCC is tuned for balanced accuracy on the pooled validation images. The test results at that cut-off are stored beside the default ones, under `tuned` in the round report, and shown in the round's details in the Results tab.
- **Early stopping.** Hospitals stop training and lower the learning rate on validation AUC, which does not depend on the class mix.
- **Fresh optimiser every round.** Each hospital compiles its model again at the start of a round, so a learning rate lowered in one round does not carry over to the next.

### Earlier runs

`results/run_7_rounds.json` and `results/run_6_rounds_partial.json` come from an earlier version of the code and a different dataset. The seven-round run ended at 84.9% accuracy and 0.922 AUC. That version pooled all images before splitting, so augmented copies of training images could appear in its test set, and its scores are likely optimistic.

## Limitations

- The manager aggregates the weights off chain and owns the contract, so it is a trusted party.
- The hospitals receive randomly shuffled data, so they all see the same kind of images.
- The training images are balanced (49% Normal) through augmented copies, but the validation and test images are about 76% OSCC, and there are only 231 distinct Normal training images.
- The manager tunes the decision threshold on the pooled validation images, which a real deployment would not allow either.
- The validation sets are small (60, 35 and 25 images per hospital) and the pooled test set has 126 images, so early stopping is noisy and the metrics move by several points from run to run.
- The dataset has no patient identifiers, so images from one patient may sit on both sides of the split.
- All hospitals run in one process on one machine, on a local test chain.
- The global model is evaluated by the manager on the pooled test images, which a real deployment would not allow.

Planned and possible improvements are listed in [TO_CONSIDER.md](TO_CONSIDER.md).
