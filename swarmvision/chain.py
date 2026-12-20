"""Blockchain helpers: accounts, the deployed contract, and waiting for events."""
import time

from swarmvision import settings


_project = None


def connect(network_name=settings.NETWORK):
    """Load the Brownie project and connect to the chain. Safe to call twice."""
    global _project
    from brownie import network, project

    if _project is None:
        _project = project.load(str(settings.PROJECT_ROOT), name="SwarmVision")
    # Read contract state straight from the chain every time. Brownie's request cache
    # can return a view call's previous value for a while after another account's
    # transaction, and the swarm nodes must not act on stale state.
    from brownie._config import CONFIG

    CONFIG.settings["eager_caching"] = False
    if not network.is_connected():
        network.connect(network_name)
    return _project


def get_manager_account():
    """Account that owns the contract and coordinates the rounds."""
    from brownie import accounts, network

    if network.show_active() not in settings.LOCAL_NETWORKS:
        raise RuntimeError("The simulation only supports a local chain: " + ", ".join(settings.LOCAL_NETWORKS))
    return accounts[0]


def load_contract(address):
    return connect().FederatedLearning.at(address)


def load_swarm_contract(address):
    return connect().SwarmLearning.at(address)


class EventCursor:
    """Reads a contract's events in order, without missing or repeating any.

    Each event name keeps its own position in the chain, so an event emitted
    before `wait_for` is called is still delivered.
    """

    def __init__(self, contract, from_block=0):
        self._contract = contract
        self._from_block = from_block
        self._positions = {}

    def wait_for(self, event_name, predicate=None, timeout=settings.EVENT_TIMEOUT_SECONDS):
        """Block until the next `event_name` event accepted by `predicate`."""
        from brownie import web3

        deadline = time.time() + timeout
        position = self._positions.get(event_name, (self._from_block, -1))
        while True:
            latest = web3.eth.block_number
            if latest >= position[0]:
                logs = self._contract.events.get_sequence(position[0], latest, event_name)
                for log in sorted(logs, key=lambda l: (l.blockNumber, l.logIndex)):
                    log_position = (log.blockNumber, log.logIndex)
                    if log_position <= position:
                        continue
                    position = log_position
                    if predicate is None or predicate(log):
                        self._positions[event_name] = position
                        return log
                self._positions[event_name] = position
            if time.time() > deadline:
                raise TimeoutError(f"Timed out waiting for event '{event_name}'")
            time.sleep(settings.EVENT_POLL_SECONDS)

    def wait_for_all_collaborators(self, function_name):
        """Block until every collaborator has called `function_name`."""
        return self.wait_for(
            "EveryCollaboratorHasCalledOnlyOnce",
            predicate=lambda log: log.args.functionName == function_name,
        )
