"""App-level encryption for uploaded files and sensitive text, with AES-256-GCM.

Each file gets its own random key (a data key) that encrypts it; the master key
wraps the data key, and both are bound to the document's ID so a sealed file
can't be swapped onto another document. Text (chat messages, conversation
titles, provenance quotes) is sealed with the master key directly.

The master key comes only from the environment: DOCUMENT_MASTER_KEY, 32 random
bytes in URL-safe base64 (the Fernet key format), with
DOCUMENT_MASTER_KEY_VERSION. To rotate, move the old key to
DOCUMENT_MASTER_KEY_PREVIOUS and raise the version; old data keeps opening with
the previous key. Nothing here logs or returns key material or plaintext.
"""

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from amicus.config import settings
from amicus.services.errors import RejectionError

TEXT_PREFIX = "enc:v"
TEXT_AAD = b"amicus:text"
NONCE_BYTES = 12


def _decode(secret: str) -> bytes:
    try:
        key = base64.urlsafe_b64decode(secret.strip())
    except (binascii.Error, ValueError):
        key = b""
    if len(key) != 32:
        raise RejectionError(
            "document_key_invalid",
            "DOCUMENT_MASTER_KEY must be 32 random bytes in URL-safe base64.",
            503,
        )
    return key


def keyring() -> dict[int, bytes]:
    """Master keys by version: the current one and, during rotation, the previous."""
    current = settings.document_master_key.get_secret_value()
    if not current:
        raise RejectionError(
            "document_storage_unavailable",
            "Storing documents needs DOCUMENT_MASTER_KEY; ask whoever runs Amicus.",
            503,
        )
    version = settings.document_master_key_version
    keys = {version: _decode(current)}
    previous = settings.document_master_key_previous.get_secret_value()
    if previous:
        keys[version - 1] = _decode(previous)
    return keys


def _seal(key: bytes, data: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, data, aad)


def _open(key: bytes, sealed: bytes, aad: bytes) -> bytes:
    try:
        return AESGCM(key).decrypt(sealed[:NONCE_BYTES], sealed[NONCE_BYTES:], aad)
    except InvalidTag:
        raise _unreadable() from None


def _unreadable() -> RejectionError:
    return RejectionError(
        "document_unreadable", "This item can no longer be decrypted.", 409
    )


def _master(version: int) -> bytes:
    key = keyring().get(version)
    if key is None:
        raise _unreadable()
    return key


def seal_file(data: bytes, aad: bytes) -> tuple[int, bytes, bytes]:
    """Returns (master key version, wrapped data key, ciphertext)."""
    version = settings.document_master_key_version
    data_key = AESGCM.generate_key(bit_length=256)
    wrapped = _seal(_master(version), data_key, aad)
    return version, wrapped, _seal(data_key, data, aad)


def open_file(version: int, wrapped: bytes, ciphertext: bytes, aad: bytes) -> bytes:
    data_key = _open(_master(version), wrapped, aad)
    return _open(data_key, ciphertext, aad)


def seal_text(text: str) -> str:
    version = settings.document_master_key_version
    sealed = _seal(_master(version), text.encode(), TEXT_AAD)
    return f"{TEXT_PREFIX}{version}:{base64.urlsafe_b64encode(sealed).decode()}"


def open_text(value: str) -> str:
    """Opens sealed text. Text stored before encryption began reads as it is."""
    if not value.startswith(TEXT_PREFIX):
        return value
    version, _, body = value[len(TEXT_PREFIX) :].partition(":")
    if not version.isdigit():
        raise _unreadable()
    sealed = base64.urlsafe_b64decode(body)
    return _open(_master(int(version)), sealed, TEXT_AAD).decode()
