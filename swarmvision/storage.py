"""Off-chain storage of model weights on IPFS, optionally encrypted."""
import hashlib
import hmac
import io
import os

import ipfshttpclient
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from swarmvision import settings
from swarmvision.serialization import decode_weights, encode_weights

MAGIC = b"SVENC1"
NONCE_BYTES = 12


def new_key():
    """A fresh 256-bit key for one run."""
    return os.urandom(32)


def encrypt(key, data):
    """AES-256-GCM with a nonce derived from the data.

    The same weights always give the same bytes, and so the same IPFS hash.
    Swarm learning needs that: the hospitals agree on a merged model by
    comparing its hash. The only thing this reveals is that two uploads are equal.
    """
    nonce = hmac.new(key, data, hashlib.sha256).digest()[:NONCE_BYTES]
    return MAGIC + nonce + AESGCM(key).encrypt(nonce, data, None)


def decrypt(key, blob):
    if not blob.startswith(MAGIC):
        return blob  # stored without encryption
    if key is None:
        raise PermissionError("These weights are encrypted and no key was given.")
    nonce = blob[len(MAGIC) : len(MAGIC) + NONCE_BYTES]
    return AESGCM(key).decrypt(nonce, blob[len(MAGIC) + NONCE_BYTES :], None)


def save_keys(key, names):
    """Give every hospital its own copy of the key, as the simulation's key exchange."""
    settings.KEYS_DIR.mkdir(parents=True, exist_ok=True)
    for name in names:
        path = settings.KEYS_DIR / f"{name}.key"
        path.write_text(key.hex())
        path.chmod(0o600)


def load_key(name):
    """A hospital's key, or None when the run does not encrypt its weights."""
    path = settings.KEYS_DIR / f"{name}.key"
    return bytes.fromhex(path.read_text().strip()) if path.exists() else None


class WeightStore:
    def __init__(self, key=None):
        address = (settings.IPFS_MULTIADDR,) if settings.IPFS_MULTIADDR else ()
        self._client = ipfshttpclient.connect(*address)
        self._key = key

    def put(self, weights):
        """Upload weights and return their IPFS hash as bytes, ready for the chain."""
        data = encode_weights(weights)
        if self._key:
            data = encrypt(self._key, data)
        result = self._client.add(io.BytesIO(data), pin=settings.IPFS_PIN)
        return result["Hash"].encode("utf-8")

    def get(self, ipfs_hash):
        """Download the weights stored under `ipfs_hash` (bytes or str)."""
        if isinstance(ipfs_hash, bytes):
            ipfs_hash = ipfs_hash.decode("utf-8")
        return decode_weights(decrypt(self._key, self._client.cat(ipfs_hash)))
