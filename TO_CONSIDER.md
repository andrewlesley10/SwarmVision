# To consider

Ideas for later. None of this is implemented; the system currently runs as described in the README.

## 1. Move the federated learning layer to Flower

- **What:** replace the custom round orchestration with [Flower](https://flower.ai), keeping the smart contract and IPFS as the coordination and audit layer around it.
- **Why:** Flower ships tested aggregation strategies (FedAvg, FedProx and others), so comparing strategies becomes a configuration change instead of new code.
- **Cost:** the manager and collaborator scripts would be reworked into a Flower server strategy and Flower clients. The contract calls would move into the strategy's round hooks.
- **Alternative:** keep the custom code and describe it as custom federated averaging.
- **How it would fit with the blockchain:** Flower is customisable enough for this. A custom strategy and custom clients are supported, so the pattern would be:
  - Flower runs the training rounds and the aggregation.
  - A small bridge in the strategy stores each round's weights on IPFS and records the hash on the smart contract.
  - The contract keeps its role as the access list and the audit trail.
- **What it does not change:** Flower's server is still a central coordinator, so this keeps the audit trail on chain but does not remove the trusted party (see item 4).

### Proposed design

```mermaid
flowchart LR
    subgraph Hospitals
        A[Flower client: Alpha]
        B[Flower client: Beta]
        G[Flower client: Gamma]
    end
    S[Flower server<br/>ChainStrategy]
    C[(FederatedLearning<br/>smart contract)]
    I[(IPFS)]
    D[Dashboard API]

    S -- global weights --> A & B & G
    A & B & G -- local weights --> S
    A & B & G -- weights hash --> C
    A & B & G -- weights --> I
    S -- aggregated weights --> I
    S -- aggregated hash, round state --> C
    D -- reads state and history --> C
```

One round, step by step:

1. The Flower server picks the hospitals for the round and sends them the global weights.
2. Each Flower client trains locally, uploads its weights to IPFS, and records the hash on the contract with its own account (`send_weights`). It then returns the weights to the server as Flower expects.
3. The strategy checks each returned update against the hash the hospital recorded on chain, and drops any that do not match.
4. The strategy aggregates (FedAvg, FedProx or similarity-weighted), uploads the result to IPFS, and records its hash on the contract (`send_aggregated_weights`).
5. The strategy evaluates the global model and writes the round report, as the manager does today.

So Flower moves the weights and runs the rounds, and the chain remains the access list and the tamper-evident record of who submitted what in which round.

### New technologies

- **Flower (`flwr`):** the federated learning framework. Use its simulation mode to run the three hospitals on one machine, as today.
- **Flower strategies:** `FedAvg` and `FedProx` are built in. The similarity-weighted aggregation becomes a small custom strategy.
- **Nothing else is required.** Brownie, Ganache, IPFS, TensorFlow, Flask and React stay.

### Changes to this repository

| Part | Change |
|---|---|
| `swarmvision/fl/client.py` (new) | A Flower client per hospital. `fit` reuses the training code from `scripts/collaborator.py` and adds the IPFS upload and `send_weights` call. |
| `swarmvision/fl/strategy.py` (new) | `ChainStrategy`, wrapping a Flower strategy. After aggregation it verifies hashes, uploads to IPFS, calls the contract and evaluates. |
| `swarmvision/aggregation.py` | Keep the similarity functions; wrap them as a Flower strategy. FedAvg comes from Flower. |
| `scripts/manager.py`, `scripts/collaborator.py` | Replaced by one `scripts/run_federation.py` that starts the Flower simulation. |
| `swarmvision/chain.py` | The event waiting (`EventCursor`) is no longer needed for coordination, because Flower drives the rounds. Keep the connection and account helpers. |
| `contracts/FederatedLearning.sol` | Add a round number to `send_weights` and `send_aggregated_weights`, and emit it in the events, so the audit trail is explicit about rounds. The "everyone has submitted" event is no longer what moves the round forward. |
| `backend/progress.py` | Read progress from the Flower run's output or from the chain instead of the current log lines. |
| `config/fl_config.json` | Add `strategy` (`fedavg`, `fedprox`, `similarity`) and `proximal_mu` for FedProx. |
| `requirements.txt` | Add `flwr`. Check that its dependencies resolve next to `eth-brownie` and `tensorflow` before committing to this. |
| Tests | A unit test for hash verification in the strategy, and a one-round simulation test with a tiny model. |

### Open questions to settle first

- **Flower's API has changed between versions** (classic `start_server` / `NumPyClient` versus the newer `ServerApp` / `ClientApp` with `flwr run`). Read the current documentation and pin a version before writing code.
- **Dependency fit:** `eth-brownie` pins many packages. If `flwr` does not install alongside it, the options are running the chain calls through plain `web3.py` instead of Brownie, or keeping the chain bridge in a separate process.
- **FedProx needs a client-side change:** the proximal term is added to the local loss, so the client's training step changes, not only the server strategy.

### Suggested order

1. Install Flower next to the current stack and run its simulation with the existing model and data, without the chain.
2. Add the chain bridge to the strategy and the client.
3. Add the round number to the contract and update the audit trail.
4. Switch the dashboard's progress tracking, then delete the old manager and collaborator scripts.
5. Run the comparison in item 2.

## 2. Run the comparison

The pieces exist: `fedavg`, `median` and the similarity strategies, FedProx (`proximal_mu`), the skewed split, a centralised baseline (`make centralised`), cross-validation (`make cross-validate`) and a comparison table (`make compare`). None has been run at full size.

- Run each setting once on all images, on the even and on the skewed split, and record the table from `make compare` in the README.
- Each federated run takes about four hours on an M1 with 8 GB, and cross-validation about five times a centralised run, so this belongs on a bigger machine or a free GPU notebook (Kaggle, Colab).
- FedProx here is an approximation (a pull towards the global model after each batch). If the comparison matters for a paper, implement the exact proximal term or use Flower (item 1).

## 3. (done) Uneven hospitals

Implemented as `"split": "skewed"`. See the README.

## 4. Swarm learning: next steps

Swarm learning is implemented as a second mode (`"mode": "swarm"`), with a round time limit, encrypted weights, a median merge rule and an animation. See the README. What is left:

- **A full-size run.** It has only been run on 240-image samples. Run it on all images and compare with the manager-mode result. Three nodes train at once, so this needs more than 8 GB of memory or a smaller batch size.
- **Try the Docker setup.** `docker-compose.yml` and `docker/` were written without Docker available and have never been run.
- **A chain nobody owns.** A three-validator proof-of-authority network (Hyperledger Besu or Geth) instead of the single Ganache node. This also means the hospitals sign with their own private keys instead of Ganache's unlocked accounts, which touches every script that sends a transaction.
- **A real key exchange** for the weights key, using the hospitals' key pairs, instead of files written by the setup step.
- **Flag a hospital whose vote disagrees.** Today a wrong vote is outvoted and nothing else happens.

## 5. Dataset and evaluation

- Repeat the full manager-mode run with the class-imbalance changes (balanced metrics, tuned threshold, early stopping on validation AUC, fresh optimiser every round) and replace `results/run_8_rounds.json`. The saved run predates them.
- Find out why the global model predicted a single class in rounds 1 to 4 of the saved run. Its AUC was already 0.70 in those rounds, so the ranking was partly right and the fixed 0.5 cut-off may be most of the problem. Averaging the BatchNormalization statistics of barely trained models is another suspect.
- The test set has 126 images. Report confidence intervals, or use five-fold cross-validation over the 1,224 original (non-augmented) images, augmenting only the training folds.
- Add more Normal images. Only 231 distinct Normal images are available for training. ORCHID (Zenodo) includes normal tissue; images from another lab will need stain normalisation (for example Macenko).

## 6. Dashboard follow-ups

- Move from Create React App (no longer maintained) to Vite.
- Drop the unused dependencies (MUI, emotion, react-lazylog, react-logviewer).
- Keep run state across an API restart; today it is held in memory.
