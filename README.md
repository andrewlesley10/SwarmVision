# SwarmVision

[![Tests](https://github.com/andrewlesley10/SwarmVision/actions/workflows/tests.yml/badge.svg)](https://github.com/andrewlesley10/SwarmVision/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Blockchain-coordinated federated learning for oral cancer detection.

Hospitals jointly train one image classifier without sharing patient data. Each hospital trains on its own images and shares only model weights. An Ethereum smart contract controls the training rounds and records them, and the weights themselves are stored on IPFS with only their hash on chain.

This is a research pilot that simulates three hospitals on one machine. It is not a clinical tool.

![Dashboard overview of a finished run](docs/screenshots/overview.png)

In an eight-round run on 5,192 histopathology images, the shared model reached 87.3% accuracy and 0.943 AUC on the held-out test images. See [Results](#results).

The system runs in two modes:

- **Manager mode:** a manager account coordinates the rounds and averages the weights.
- **Swarm learning mode:** there is no manager. The hospitals are equal peers that merge the weights themselves and agree on the result by voting on chain. A round survives one hospital dropping out.

## How it works

### Manager mode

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

### Swarm learning mode

```mermaid
sequenceDiagram
    participant H as Hospital nodes (Alpha, Beta, Gamma)
    participant C as SwarmLearning contract
    participant I as IPFS

    Note over C: deployed with the peers, the model and the rules. No owner.
    loop every round
        H->>H: train on local images (heartbeat to the contract)
        H->>I: upload weights
        H->>C: submitWeights(hash)
        C-->>H: QuorumReached (all three, or two after the waiting time)
        H->>I: download accepted weights, merge, upload result
        H->>C: submitMerged(hash) - a vote
        C-->>H: RoundFinalised when two votes name the same hash
        H->>H: load the agreed model, score it on own test images
    end
```

- **No special account.** The account that deploys `SwarmLearning.sol` gets no rights. Only the three registered hospitals can call it, and all three have the same rights.
- **Quorum.** Two of three is enough. A round goes on when all three have submitted, or when two have and the third has sent nothing for the waiting time (120 seconds by default). A hospital that is still training sends a heartbeat, so a slow hospital is not left out, only a silent one.
- **Round time limit.** Heartbeats keep a round open for at most two hours by default. After that, two submissions are enough whatever the third hospital sends, so nobody can hold a round open for ever.
- **Encrypted weights.** The weights stored on IPFS are encrypted with AES-256-GCM, using a key that only the hospitals hold. The same weights always encrypt to the same bytes, which the vote on the merged model's hash needs.
- **One hospital alone cannot continue.** With a single submission the round stays open. The contract tests check this.
- **Agreement by voting.** Every hospital merges the same accepted weights in the same order, so honest hospitals get the same model and the same IPFS hash. The contract finalises the round when two votes name the same hash, so one wrong or tampered merge is outvoted.
- **Rejoining.** A hospital that missed a round, or whose node was restarted, loads the latest agreed model from the contract and joins the current round.
- **Evaluation.** Nobody pools the test images. Each hospital scores the agreed model on its own test set; the dashboard adds the hospitals' counts together and shows them per hospital as well.

![One swarm round, from the How it works page](docs/screenshots/swarm-round.png)

![A swarm run with one hospital stopped](docs/screenshots/swarm-overview.png)

### Common to both modes

- **Model:** a small CNN (three convolution blocks, global average pooling, dense head) on 224×224 images, built with TensorFlow.
- **Manager-mode contract:** `FederatedLearning.sol` is a state machine (`CLOSE → OPEN → START → LEARNING → CLOSE`). It only lets authorised hospitals take part, accepts one submission per hospital per round, and emits an event when all of them have submitted.
- **Aggregation:** plain averaging (`fedavg`) by default. Also available: `median`, a value-by-value median that one hospital with extreme weights cannot move, and two similarity-weighted variants (`similarity`, `similarity_per_layer`).
- **FedProx:** set `proximal_mu` above 0 to pull each hospital's local training towards the global model, which helps when the hospitals' data differ. The pull is applied as a separate step after each batch.
- **Data split:** the dataset's own train, validation and test folders are kept as they are, and each hospital receives 50% / 30% / 20% of every folder with the same class mix (`"split": "even"`). With `"split": "skewed"` the training images are shared out unevenly by class, so Alpha sees mostly Normal tissue and Gamma mostly OSCC; validation and test sets stay evenly mixed. The dataset ships augmented copies in `train` only, so keeping the folders apart stops copies of training images from reaching the validation and test sets.
- **Augmentation:** training images get random flips, quarter turns and mild colour changes (brightness, contrast, saturation, hue) on every epoch. Validation and test images are never augmented.

## Project layout

```
contracts/      FederatedLearning.sol (manager mode), SwarmLearning.sol (swarm mode)
swarmvision/    core package
  settings.py       paths, constants, run configuration
  data.py           dataset scan, hospital split, input pipeline
  hospital.py       hospital record
  model.py          the CNN and its encoding for the chain
  training.py       one hospital's local training for one round
  aggregation.py    weight aggregation strategies
  evaluation.py     global model metrics and round reports
  serialization.py  weights <-> bytes
  storage.py        IPFS client and weight encryption
  chain.py          Brownie connection, accounts, event waiting
scripts/        entry points: deploy, setup, manager, collaborator, node (swarm mode),
                centralised, cross_validate, compare (baselines and comparison)
backend/        Flask API for the dashboard (run control, progress, chain view)
frontend/       React dashboard
tests/          unit tests and contract tests
config/         fl_config.json (run configuration), docker.json (used by Docker Compose)
docker/         Dockerfile and entrypoint for the hospital containers
.github/        test workflow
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

The run is configured in `config/fl_config.json`. Every key except `rounds`, `epochs` and `aggregation` is optional:

| Key | Values | Meaning |
|---|---|---|
| `rounds`, `epochs` | whole numbers | training rounds, and the most epochs per round |
| `aggregation` | `fedavg`, `median`, `similarity`, `similarity_per_layer` | how the weights are merged |
| `mode` | `manager` (default), `swarm` | who coordinates |
| `split` | `even` (default), `skewed` | class mix of the hospitals' training data |
| `proximal_mu` | 0 (default) to 10 | FedProx strength; 0 turns it off |
| `grace_seconds` | default 120 | swarm: how long a silent hospital is waited for |
| `round_seconds` | default 7200 | swarm: longest a round stays open; 0 for no limit |
| `encrypt_weights` | `true` (default) | swarm: encrypt the weights on IPFS |
| `dataset_limit` | 0 (default), or 30 and above | cap on the training images, for a quick run; 0 uses all of them |

All of these except `encrypt_weights` can also be set in the dashboard's Configure step. Per-round results are written to `runtime/all_rounds.json`. Run `make setup` again before each new run, because a contract serves one run.

#### Swarm learning from the command line

Set `"mode": "swarm"` in `config/fl_config.json` (and optionally `"grace_seconds"`), then:

```bash
make setup               # deploy the swarm contract with the three hospitals as peers
make node NAME=Alpha     # terminal 1
make node NAME=Beta      # terminal 2
make node NAME=Gamma     # terminal 3
```

There is no manager to start. Stop one node with Ctrl+C and the other two carry on; start it again and it rejoins from the latest agreed model. Each node writes its own results to `runtime/nodes/<name>.json`.

The three nodes train at the same time, each in its own process, so swarm mode needs more memory than manager mode. On an 8 GB machine use a sample (below) for demonstrations.

#### Swarm learning in Docker

`docker-compose.yml` runs the chain, IPFS, the setup step and one container per hospital:

```bash
docker compose up --build
docker compose stop gamma     # the other two carry on
docker compose start gamma    # Gamma rejoins
```

It uses `config/docker.json` and a 480-image sample. **These Docker files have not been run:** they were written on a machine without Docker, so expect to fix small things on first use. The dashboard is not part of the Compose setup.

#### Baselines and comparison

```bash
make centralised            # the same CNN trained on all the data in one place
make cross-validate         # 5-fold cross-validation over the 1,224 original images
make compare                # every saved run and the centralised baseline, side by side
```

`make centralised` and `make cross-validate` need neither the chain nor IPFS. They train centrally for `rounds × epochs` epochs at most, and write to `runtime/centralised.json` and `runtime/cross_validation.json`. Cross-validation reports the mean and a 95% interval for each metric.

To compare federated settings, run the system once per setting from the dashboard (for example `fedavg`, `fedavg` with FedProx, `median`, each on the even and the skewed split, in manager and in swarm mode), then `make compare`.

For a quick check on a small sample, cap the training images: set `"dataset_limit": 240` in `config/fl_config.json`, or fill in **Training images** in the dashboard's Configure step. The cap is applied when the data is split, so it takes effect at the next `make setup`.

The environment variable `SWARMVISION_DATASET_LIMIT` does the same and overrides the configuration when it is set:

```bash
export SWARMVISION_DATASET_LIMIT=240
```

### From the dashboard

```bash
make backend     # API on http://localhost:5003
make frontend    # dashboard on http://localhost:3000
```

The dashboard has three pages:

- **Run:** the live run. The pipeline on the left walks through it: **Configure**, **Initialise network**, **Hospitals join**, **Train**. With the mode set to swarm learning the last two steps become one, **Start nodes**, and every hospital card in the Overview gets a button to stop its node or start it again. Each step unlocks when the one before it is done, and a run can be stopped at any time. Four tabs show the run:
  - **Overview:** round progress and one card per hospital with its training status.
  - **Logs:** output of the hospitals, the coordinator and the network setup, with transaction lines hidden by default.
  - **Results:** accuracy, AUC, loss and OSCC recall per round.
  - **Audit trail:** every transaction sent to the contract, with the IPFS hash of the weights. In swarm mode it shows the submissions and votes of each hospital; heartbeats are hidden unless asked for.

![Audit trail of a swarm run](docs/screenshots/swarm-audit-trail.png)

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

This runs the unit tests (data split, aggregation, serialization, encryption, metrics, run archive, progress parsing) and the contract tests on Brownie's built-in development chain. The swarm contract tests cover the quorum, the waiting time, heartbeats, the round time limit, a late submission, a wrong vote being outvoted, a repeated vote after disagreement, and a single hospital being unable to continue.

The same tests and the dashboard build run on GitHub on every push (`.github/workflows/tests.yml`).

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

- In manager mode the manager aggregates the weights off chain and owns the contract, so it is a trusted party. Swarm mode removes it.
- Swarm mode has only been run on small samples (240 training images, 2 to 3 rounds), to check the protocol. It has no full-size results yet.
- In swarm mode the chain is still a single local Ganache node, not a network with one validator per hospital.
- The weights key is handed to the hospitals as files written by the setup step. A real deployment would exchange it using the hospitals' own key pairs.
- The baseline, cross-validation, FedProx, median and skewed-split code has only been run on small samples. No full-size comparison has been made yet.
- FedProx is applied as a separate step after each batch, which approximates the original method; it is not the exact proximal term in the loss.
- In swarm mode AUC and loss are averages of the hospitals' own figures, weighted by test images, not values computed on a pooled test set.
- The hospitals receive randomly shuffled data, so they all see the same kind of images.
- The training images are balanced (49% Normal) through augmented copies, but the validation and test images are about 76% OSCC, and there are only 231 distinct Normal training images.
- In manager mode the manager tunes the decision threshold on the pooled validation images, which a real deployment would not allow either. In swarm mode each hospital tunes its own.
- The validation sets are small (60, 35 and 25 images per hospital) and the pooled test set has 126 images, so early stopping is noisy and the metrics move by several points from run to run.
- The dataset has no patient identifiers, so images from one patient may sit on both sides of the split.
- Everything runs on one machine, on a local test chain. In manager mode all hospitals share one process; in swarm mode each has its own.
- In manager mode the global model is evaluated by the manager on the pooled test images, which a real deployment would not allow.

Planned and possible improvements are listed in [TO_CONSIDER.md](TO_CONSIDER.md).
