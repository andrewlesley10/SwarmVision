# SwarmVision task runner. Run `make help` for the list of targets.
VENV    := .venv
BIN     := $(VENV)/bin
NETWORK ?= fl-local
PORT    ?= 7545

.PHONY: help install network chain ipfs setup manager collaborator node centralised cross-validate compare backend frontend test clean

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

install: ## Create the virtual environment and install Python and frontend dependencies
	uv venv --python 3.11 $(VENV)
	uv pip install --python $(BIN)/python -r requirements.txt --override requirements-overrides.txt
	cd frontend && npm install

network: ## Register the local chain with Brownie (once per machine)
	$(BIN)/brownie networks add Ethereum $(NETWORK) host=http://127.0.0.1:$(PORT) chainid=5777

chain: ## Start a local Ganache chain (keep it running)
	ganache --server.port $(PORT) --chain.networkId 5777 --chain.chainId 5777 \
		--wallet.totalAccounts 10 --miner.blockGasLimit 30000000

ipfs: ## Start the IPFS daemon (keep it running)
	ipfs daemon

setup: ## Split the data, deploy the contract and register the hospitals
	SWARMVISION_NETWORK=$(NETWORK) $(BIN)/python -m scripts.setup

manager: ## Start the manager (run `make collaborator` in another terminal)
	SWARMVISION_NETWORK=$(NETWORK) $(BIN)/python -m scripts.manager

collaborator: ## Start the hospitals
	SWARMVISION_NETWORK=$(NETWORK) $(BIN)/python -m scripts.collaborator

node: ## Swarm mode: start one hospital node, e.g. `make node NAME=Alpha`
	SWARMVISION_NETWORK=$(NETWORK) $(BIN)/python -m scripts.node $(NAME)

centralised: ## Baseline: train the same CNN on all the data in one place
	$(BIN)/python -m scripts.centralised

cross-validate: ## Cross-validate the CNN over the original images (FOLDS=5)
	$(BIN)/python -m scripts.cross_validate $(FOLDS)

compare: ## Print the saved runs side by side
	$(BIN)/python -m scripts.compare

backend: ## Start the dashboard API on port 5003
	$(BIN)/python -m backend.app

frontend: ## Start the dashboard on port 3000
	cd frontend && npm start

test: ## Run the unit and contract tests
	$(BIN)/brownie test

clean: ## Remove build output and run-time state (saved runs in runs/ are kept)
	rm -rf build runtime reports .pytest_cache .hypothesis
