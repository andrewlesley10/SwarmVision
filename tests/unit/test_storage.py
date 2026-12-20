import pytest

from swarmvision.storage import decrypt, encrypt, new_key


def test_encryption_round_trip():
    key = new_key()
    blob = encrypt(key, b"model weights")
    assert b"model weights" not in blob
    assert decrypt(key, blob) == b"model weights"


def test_same_weights_give_the_same_bytes():
    key = new_key()
    assert encrypt(key, b"merged model") == encrypt(key, b"merged model")
    assert encrypt(key, b"merged model") != encrypt(key, b"another model")
    assert encrypt(key, b"merged model") != encrypt(new_key(), b"merged model")


def test_wrong_or_missing_key_cannot_read():
    blob = encrypt(new_key(), b"model weights")
    with pytest.raises(Exception):
        decrypt(new_key(), blob)
    with pytest.raises(PermissionError):
        decrypt(None, blob)


def test_tampered_weights_are_rejected():
    key = new_key()
    blob = bytearray(encrypt(key, b"model weights"))
    blob[-1] ^= 1
    with pytest.raises(Exception):
        decrypt(key, bytes(blob))


def test_unencrypted_weights_pass_through():
    assert decrypt(None, b"[[1.0]]") == b"[[1.0]]"
