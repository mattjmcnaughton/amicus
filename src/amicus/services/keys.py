"""Each User's own OpenRouter key, after Accanto's per-user model keys.

The key is checked with OpenRouter, then stored as Fernet ciphertext with its
last four characters. It is decrypted only to call a model, held as SecretStr,
and never returned, logged or put in an error. There is no operator key.
"""

import structlog
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.config import settings
from amicus.models import ModelKey, User
from amicus.services import llm
from amicus.services.errors import RejectionError

log = structlog.get_logger()
PREFIX = "sk-or-"


def _cipher() -> MultiFernet:
    """The first key encrypts; any listed key decrypts, so keys can rotate."""
    secret = settings.key_encryption_key.get_secret_value()
    if not secret.strip():
        raise RejectionError(
            "key_storage_unavailable",
            "Saving keys needs KEY_ENCRYPTION_KEY; ask whoever runs Amicus.",
            503,
        )
    return MultiFernet([Fernet(k.strip()) for k in secret.split(",") if k.strip()])


async def read(session: AsyncSession, user: User) -> dict:
    row = await session.get(ModelKey, user.id)
    return {
        "hint": row.hint if row else None,
        "model": settings.model,
        "provider": llm.provider_label(),
        "think_harder_model": settings.think_harder_model,
    }


async def save(session: AsyncSession, user: User, key: str) -> dict:
    key = key.strip()
    if not key.startswith(PREFIX) or not 20 <= len(key) <= 400:
        raise RejectionError(
            "model_key_invalid", "Paste an OpenRouter key; it starts with sk-or-."
        )
    cipher = _cipher()
    await llm.check_key(SecretStr(key))
    row = await session.get(ModelKey, user.id)
    if row is None:
        row = ModelKey(user_id=user.id, ciphertext="", hint="")
        session.add(row)
    row.ciphertext = cipher.encrypt(key.encode()).decode()
    row.hint = key[-4:]
    await session.commit()
    log.info("model_key_saved", user_id=str(user.id))
    return await read(session, user)


async def remove(session: AsyncSession, user: User) -> dict:
    row = await session.get(ModelKey, user.id)
    if row is not None:
        await session.delete(row)
        await session.commit()
    return await read(session, user)


async def key_for(session: AsyncSession, user: User) -> SecretStr | None:
    """The User's key for a model call; None with the stub, which needs none."""
    if settings.model == llm.STUB:
        return None
    row = await session.get(ModelKey, user.id)
    if row is None:
        raise RejectionError(
            "model_key_required", "Add your OpenRouter key in Settings first.", 403
        )
    try:
        return SecretStr(_cipher().decrypt(row.ciphertext.encode()).decode())
    except InvalidToken:
        raise RejectionError(
            "model_key_unreadable",
            "Your saved OpenRouter key can no longer be read. Paste it again.",
            409,
        ) from None
