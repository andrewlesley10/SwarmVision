"""Off-chain storage of model weights on IPFS."""
import io

import ipfshttpclient

from swarmvision import settings
from swarmvision.serialization import decode_weights, encode_weights


class WeightStore:
    def __init__(self):
        self._client = ipfshttpclient.connect()

    def put(self, weights):
        """Upload weights and return their IPFS hash as bytes, ready for the chain."""
        result = self._client.add(io.BytesIO(encode_weights(weights)), pin=settings.IPFS_PIN)
        return result["Hash"].encode("utf-8")

    def get(self, ipfs_hash):
        """Download the weights stored under `ipfs_hash` (bytes or str)."""
        if isinstance(ipfs_hash, bytes):
            ipfs_hash = ipfs_hash.decode("utf-8")
        return decode_weights(self._client.cat(ipfs_hash))
