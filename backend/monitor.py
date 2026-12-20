"""Read-only view of the services and the chain: health, contract state, audit trail."""
import json
import urllib.request

from swarmvision import settings

CHAIN_URL = settings.CHAIN_URL
IPFS_URL = f"{settings.IPFS_API_URL}/api/v0/version"
CONTRACT_BUILDS = settings.PROJECT_ROOT / "build" / "contracts"
CONTRACT_NAMES = {"manager": "FederatedLearning", "swarm": "SwarmLearning"}
SWARM_PHASES = ("SUBMIT", "MERGE", "DONE")
# Arguments too large or not meaningful to show in the audit trail.
HIDDEN_ARGUMENTS = {"send_model": "model architecture", "send_compile_info": "compile settings"}


def _post_json(url, payload=None, timeout=1.5):
    data = json.dumps(payload).encode() if payload is not None else b""
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def check_chain():
    try:
        result = _post_json(
            CHAIN_URL, {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}
        )
        return {"ok": True, "block": int(result["result"], 16)}
    except Exception:
        return {"ok": False, "block": None}


def check_ipfs():
    try:
        return {"ok": True, "version": _post_json(IPFS_URL)["Version"]}
    except Exception:
        return {"ok": False, "version": None}


def read_simulation():
    """Contract and hospitals of the current simulation, or None before setup."""
    if not settings.SIMULATION_STATE_PATH.exists():
        return None
    with open(settings.SIMULATION_STATE_PATH) as f:
        state = json.load(f)
    hospitals = [
        {
            "name": name,
            "address": data["address"],
            "samples": {split: len(samples) for split, samples in data["dataset"].items()},
        }
        for name, data in state["hospitals"].items()
    ]
    return {"contract": state["contract"], "hospitals": hospitals}


class ChainView:
    """Reads the contract's state and transaction history, caching blocks already seen."""

    def __init__(self):
        self._address = None
        self._entries = []
        self._next_block = 0

    @staticmethod
    def _mode(simulation):
        return simulation["contract"].get("mode", "manager")

    def _contract(self, simulation):
        from web3 import Web3

        w3 = Web3(Web3.HTTPProvider(CHAIN_URL, request_kwargs={"timeout": 3}))
        with open(CONTRACT_BUILDS / f"{CONTRACT_NAMES[self._mode(simulation)]}.json") as f:
            abi = json.load(f)["abi"]
        return w3, w3.eth.contract(address=simulation["contract"]["address"], abi=abi)

    def state(self, simulation):
        if not simulation:
            return None
        try:
            _, contract = self._contract(simulation)
            if self._mode(simulation) == "swarm":
                round_number, phase, _, _, total = contract.functions.status().call()
                phase = SWARM_PHASES[phase]
                return phase if phase == "DONE" else f"ROUND {round_number}/{total} {phase}"
            return contract.functions.get_state().call()
        except Exception:
            return None

    def audit_trail(self, simulation):
        """Every transaction sent to the contract, oldest first."""
        if not simulation:
            return []
        address = simulation["contract"]["address"]
        if address != self._address:
            self._address = address
            self._entries = []
            self._next_block = simulation["contract"]["deploy_block"]

        w3, contract = self._contract(simulation)
        actors = {h["address"].lower(): h["name"] for h in simulation["hospitals"]}
        events = {
            w3.keccak(text=f"{e['name']}({','.join(i['type'] for i in e['inputs'])})").hex(): e["name"]
            for e in contract.abi
            if e["type"] == "event"
        }
        if self._mode(simulation) == "manager":
            actors[contract.functions.owner().call().lower()] = "Manager"

        latest = w3.eth.block_number
        for number in range(self._next_block, latest + 1):
            block = w3.eth.get_block(number, full_transactions=True)
            for tx in block.transactions:
                receipt = w3.eth.get_transaction_receipt(tx["hash"])
                deployed = (receipt.get("contractAddress") or "").lower() == address.lower()
                if not deployed and (tx["to"] or "").lower() != address.lower():
                    continue
                self._entries.append(self._entry(contract, tx, receipt, block, actors, events, deployed))
        self._next_block = latest + 1
        return self._entries

    @staticmethod
    def _entry(contract, tx, receipt, block, actors, events, deployed):
        function, detail = "deploy contract", None
        if not deployed:
            decoded_function, arguments = contract.decode_function_input(tx["input"])
            function = decoded_function.fn_name
            if function in HIDDEN_ARGUMENTS:
                detail = HIDDEN_ARGUMENTS[function]
            else:
                for value in arguments.values():
                    detail = value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)
                    if isinstance(value, str):
                        detail = actors.get(value.lower(), value)
        return {
            "block": block["number"],
            "time": block["timestamp"],
            "tx": tx["hash"].hex(),
            "from": tx["from"],
            "actor": actors.get(tx["from"].lower(), "Deployer" if deployed else "Unknown"),
            "function": function,
            "detail": detail,
            "events": [
                events[log["topics"][0].hex()]
                for log in receipt["logs"]
                if log["topics"] and log["topics"][0].hex() in events
            ],
            "ok": receipt["status"] == 1,
        }
