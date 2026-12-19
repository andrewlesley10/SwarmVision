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

## 2. Compare aggregation strategies properly

- Run FedAvg, FedProx and the similarity-weighted strategy (already in `swarmvision/aggregation.py`, selectable in `config/fl_config.json`) on the same split and seed.
- Add a centralised baseline: the same CNN trained on all the data in one place.
- Report accuracy, AUC and recall on the OSCC class for each.

## 3. Uneven (non-IID) hospitals

- Today the images are shuffled before being shared out, so every hospital sees the same kind of data.
- Add a skewed split, for example different class ratios per hospital, which is where FedProx and similarity weighting are expected to help.

## 4. Swarm learning: no central coordinator

This was the original idea behind the project's name. Today a manager process owns the contract, aggregates the weights and moves the rounds forward, so it is a trusted central party. In swarm learning the hospitals are equal peers and the contract alone coordinates them.

Note that this and the Flower route (item 1) pull in different directions: Flower keeps a central server, swarm learning removes it. Pick one as the main line. Swarm learning matches the project's claim of "no trusted coordinator" better.

### Proposed design

```mermaid
flowchart LR
    subgraph Peers
        A[Node Alpha<br/>own process, own account]
        B[Node Beta<br/>own process, own account]
        G[Node Gamma<br/>own process, own account]
    end
    C[(SwarmLearning<br/>smart contract)]
    I[(IPFS)]

    A & B & G -- 1. weights --> I
    A & B & G -- 2. submit weights hash --> C
    C -- 3. event: quorum reached --> A & B & G
    A & B & G -- 4. fetch peers' weights --> I
    A & B & G -- 5. submit hash of merged model --> C
    C -- 6. event: round finalised --> A & B & G
```

One round, step by step:

1. Every node trains on its own data and uploads its weights to IPFS.
2. Every node records its weights hash on the contract for the current round.
3. When a quorum has submitted (for example two of three), or a deadline measured in blocks has passed, the contract emits `QuorumReached` with the list of accepted hashes.
4. Every node downloads the accepted weights and merges them locally. The merge is deterministic, so honest nodes arrive at the same model.
5. Every node records the hash of its merged model. This is a vote.
6. When a quorum of nodes has voted for the same hash, the contract stores it as the round's global model, emits `RoundFinalised`, and opens the next round. No account has special rights.

What this gives: no owner-only functions, a round that continues when one node drops out, and an on-chain record that the peers agreed on the merged model.

### New technologies

- **None are strictly required.** The same stack (Solidity, Ganache, Brownie, IPFS, TensorFlow) is enough to simulate it on one machine.
- **Optional, for a stronger demonstration:**
  - A robust merge rule (coordinate-wise median or trimmed mean) so one bad node cannot wreck the model.
  - A multi-node private chain (for example Hyperledger Besu or Geth with proof of authority, one validator per hospital) instead of Ganache, so the chain itself is not run by one party either.
  - Docker Compose, one container per hospital, to show the peers really are separate.

### Changes to this repository

| Part | Change |
|---|---|
| `contracts/SwarmLearning.sol` (new) | Replaces `FederatedLearning.sol`. Peer registration, a round counter, `submitWeights(round, hash)`, quorum and block deadline, `submitMerged(round, hash)` as a vote, finalisation by majority, and events for each step. No `onlyOwner` functions after setup. |
| `scripts/node.py` (new) | One peer. Takes a hospital name, runs train, submit, wait for quorum, merge, vote, wait for finalisation, in a loop. Started once per hospital. |
| `scripts/manager.py`, `scripts/collaborator.py` | Removed. |
| `scripts/setup.py` | Deploys the contract and registers the peers, then has no further role. In a stricter version the peers register themselves and approve each other. |
| `swarmvision/aggregation.py` | The merge must be bit-for-bit deterministic across nodes: fixed ordering of the inputs (sort by hash) and fixed float handling. Add the median rule. |
| `swarmvision/evaluation.py` | Each node evaluates the merged model on its own test set. There is no pooled test set any more, because nobody holds everyone's data. The dashboard averages the nodes' reports. |
| `swarmvision/chain.py` | `EventCursor` stays and becomes central: every node uses it to follow the contract. |
| `backend/` | One process runner per node instead of manager and collaborator. Progress comes from the contract's round state and events. |
| `frontend/` | The pipeline becomes Configure, Deploy, Start nodes. Add a per-node stop button to demonstrate a node dropping out, and show votes per round in the audit trail. |
| Tests | Contract tests for quorum, deadline, a late submission, a wrong vote, and a node missing a round. A unit test that the merge gives the same hash regardless of input order. |

### Things to decide

- **Quorum size and deadline.** With three nodes, two of three is the natural choice.
- **What a node does after missing a round:** rejoin from the latest finalised model, which the contract holds the hash of.
- **Disagreement on the merged hash:** the round is not finalised and is repeated, or the minority is flagged. Decide which and record it on chain.
- **Privacy:** weights on IPFS are readable by anyone who has the hash. Encrypting them for the registered peers would be the next step.

### Suggested order

1. Write `SwarmLearning.sol` with its contract tests.
2. Write `scripts/node.py` and run three nodes by hand with plain averaging.
3. Make the merge deterministic and add the vote step.
4. Update the backend and dashboard, including the node-dropout demonstration.
5. Add the median rule, then consider the multi-node chain.

## 5. Dataset and evaluation

- Repeat the full run with the class-imbalance changes (balanced metrics, tuned threshold, early stopping on validation AUC, fresh optimiser every round) and replace `results/run_8_rounds.json`. The saved run predates them.
- Find out why the global model predicted a single class in rounds 1 to 4 of the saved run. Its AUC was already 0.70 in those rounds, so the ranking was partly right and the fixed 0.5 cut-off may be most of the problem. Averaging the BatchNormalization statistics of barely trained models is another suspect.
- The test set has 126 images. Report confidence intervals, or use five-fold cross-validation over the 1,224 original (non-augmented) images, augmenting only the training folds.
- Add more Normal images. Only 231 distinct Normal images are available for training. ORCHID (Zenodo) includes normal tissue; images from another lab will need stain normalisation (for example Macenko).

## 6. Dashboard follow-ups

- Move from Create React App (no longer maintained) to Vite.
- Drop the unused dependencies (MUI, emotion, react-lazylog, react-logviewer).
- Keep run state across an API restart; today it is held in memory.
