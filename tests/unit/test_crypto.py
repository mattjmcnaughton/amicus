"""Sealed files and text: bound to their document, rotatable, tamper-evident."""

import uuid

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from amicus.config import settings
from amicus.services import crypto
from amicus.services.errors import RejectionError

OLD, NEW = Fernet.generate_key().decode(), Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def master_key(monkeypatch):
    monkeypatch.setattr(settings, "document_master_key", SecretStr(OLD))
    monkeypatch.setattr(settings, "document_master_key_version", 1)
    monkeypatch.setattr(settings, "document_master_key_previous", SecretStr(""))


def unreadable(call) -> str:
    with pytest.raises(RejectionError) as error:
        call()
    return error.value.code


def test_a_file_opens_only_for_its_own_document_and_untampered():
    doc, other = uuid.uuid4().bytes, uuid.uuid4().bytes
    version, wrapped, sealed = crypto.seal_file(b"%PDF-1.4 synthetic", doc)
    assert b"synthetic" not in sealed and b"synthetic" not in wrapped
    assert crypto.open_file(version, wrapped, sealed, doc) == b"%PDF-1.4 synthetic"
    assert unreadable(lambda: crypto.open_file(version, wrapped, sealed, other)) == (
        "document_unreadable"
    )
    flipped = sealed[:-1] + bytes([sealed[-1] ^ 1])
    assert unreadable(lambda: crypto.open_file(version, wrapped, flipped, doc)) == (
        "document_unreadable"
    )


def test_rotation_keeps_old_data_readable_and_seals_new_data_with_the_new_key(
    monkeypatch,
):
    doc = uuid.uuid4().bytes
    old_file = crypto.seal_file(b"before rotation", doc)
    old_text = crypto.seal_text("Willowbrook Dermatology")
    monkeypatch.setattr(settings, "document_master_key", SecretStr(NEW))
    monkeypatch.setattr(settings, "document_master_key_version", 2)
    monkeypatch.setattr(settings, "document_master_key_previous", SecretStr(OLD))
    assert crypto.open_file(*old_file, doc) == b"before rotation"
    assert crypto.open_text(old_text) == "Willowbrook Dermatology"
    new_text = crypto.seal_text("after")
    assert new_text.startswith("enc:v2:")
    # Once the old key is dropped, data it sealed can't be opened by mistake.
    monkeypatch.setattr(settings, "document_master_key_previous", SecretStr(""))
    assert crypto.open_text(new_text) == "after"
    assert unreadable(lambda: crypto.open_text(old_text)) == "document_unreadable"


def test_text_from_before_encryption_reads_as_is_and_a_missing_key_refuses(
    monkeypatch,
):
    assert crypto.open_text("Checked the EOB") == "Checked the EOB"
    monkeypatch.setattr(settings, "document_master_key", SecretStr(""))
    assert unreadable(lambda: crypto.seal_text("x")) == "document_storage_unavailable"
    monkeypatch.setattr(settings, "document_master_key", SecretStr("too-short"))
    assert unreadable(lambda: crypto.seal_text("x")) == "document_key_invalid"
