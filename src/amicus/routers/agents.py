"""Outside agents: each User's agent keys, and each Entity's agent settings.

Only a signed-in person reaches these; no agent tool may call them, so no agent
applies its own changes.
"""

import uuid

from fastapi import APIRouter, Response

from amicus import dtos
from amicus.auth import CurrentUser, Session
from amicus.services import agent_keys, agent_writes

router = APIRouter(prefix="/api/entities/{entity_id}", tags=["agents"])


@router.get("/agent-settings")
async def read_agent_settings(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> dtos.AgentSettings:
    return await agent_keys.read_settings(session, user, entity_id)


@router.put("/agent-settings")
async def change_agent_settings(
    entity_id: uuid.UUID,
    body: dtos.AgentSettings,
    session: Session,
    user: CurrentUser,
) -> dtos.AgentSettings:
    return await agent_keys.change_settings(session, user, entity_id, body)


@router.get("/agent-keys")
async def list_agent_keys(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dtos.AgentKeyOut]:
    return await agent_keys.listed(session, user, entity_id)


@router.post("/agent-keys", status_code=201)
async def create_agent_key(
    entity_id: uuid.UUID,
    body: dtos.AgentKeyIn,
    response: Response,
    session: Session,
    user: CurrentUser,
) -> dtos.AgentKeyCreated:
    response.headers["Cache-Control"] = "no-store"
    return await agent_keys.create(session, user, entity_id, body.name)


@router.delete("/agent-keys/{key_id}", status_code=204)
async def revoke_agent_key(
    entity_id: uuid.UUID, key_id: uuid.UUID, session: Session, user: CurrentUser
) -> None:
    await agent_keys.revoke(session, user, entity_id, key_id)


@router.get("/agent-writes")
async def list_agent_writes(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dtos.AgentWriteOut]:
    """Changes outside agents asked for that wait for a person (Ask first)."""
    return await agent_writes.list_open(session, user, entity_id)


@router.post("/agent-writes/{write_id}/apply")
async def apply_agent_write(
    entity_id: uuid.UUID, write_id: uuid.UUID, session: Session, user: CurrentUser
) -> dtos.AgentWriteOut:
    return await agent_writes.apply(session, user, entity_id, write_id)


@router.post("/agent-writes/{write_id}/decline")
async def decline_agent_write(
    entity_id: uuid.UUID, write_id: uuid.UUID, session: Session, user: CurrentUser
) -> dtos.AgentWriteOut:
    return await agent_writes.decline(session, user, entity_id, write_id)
