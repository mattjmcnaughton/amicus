"""Chat with documents, proposals, plans and the User's own model key."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from amicus import dtos
from amicus.auth import CurrentUser, Session
from amicus.config import settings
from amicus.models import Document
from amicus.repositories import ledger as repo
from amicus.services import assistant, chat, keys, plans, storage
from amicus.services.errors import NotFoundError, RejectionError
from amicus.services.ledger import entity_for

router = APIRouter(prefix="/api", tags=["chat"])
ENTITY = "/entities/{entity_id}"


class KeyIn(BaseModel):
    key: str = Field(min_length=1, max_length=400)


class ConfirmIn(BaseModel):
    edits: dict[str, Any] = {}


class PlanEditIn(BaseModel):
    target: str = Field(pattern="^(plan|accumulator|cost_share|deadline)$")
    target_id: uuid.UUID | None = None
    field: str = Field(min_length=1, max_length=40)
    value: Any = None


# --- Model key ----------------------------------------------------------------


@router.get("/model-key")
async def get_key(session: Session, user: CurrentUser) -> dict:
    return await keys.read(session, user)


@router.put("/model-key")
async def put_key(body: KeyIn, session: Session, user: CurrentUser) -> dict:
    return await keys.save(session, user, body.key)


@router.delete("/model-key")
async def delete_key(session: Session, user: CurrentUser) -> dict:
    return await keys.remove(session, user)


# --- Chat access -------------------------------------------------------------


@router.get(ENTITY + "/chat-settings")
async def read_chat_settings(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> dtos.ChatSettings:
    return await assistant.read_settings(session, user, entity_id)


@router.put(ENTITY + "/chat-settings")
async def change_chat_settings(
    entity_id: uuid.UUID, body: dtos.ChatSettings, session: Session, user: CurrentUser
) -> dtos.ChatSettings:
    return await assistant.change_settings(session, user, entity_id, body)


@router.get(ENTITY + "/chat-suggestions")
async def chat_suggestions(
    entity_id: uuid.UUID,
    session: Session,
    user: CurrentUser,
    screen: Literal["log", "chat", "spending", "settings", "glossary"] = "chat",
) -> dict:
    return {
        "suggestions": await assistant.suggestions(session, user, entity_id, screen)
    }


# --- Conversations ------------------------------------------------------------


@router.get(ENTITY + "/conversations")
async def list_conversations(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dict]:
    entity = await entity_for(session, user, entity_id)
    return await chat.list_conversations(session, entity, user)


@router.post(ENTITY + "/conversations", status_code=201)
async def create_conversation(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> dict:
    entity = await entity_for(session, user, entity_id)
    return await chat.create_conversation(session, entity, user)


@router.get(ENTITY + "/conversations/{conversation_id}")
async def get_conversation(
    entity_id: uuid.UUID,
    conversation_id: uuid.UUID,
    session: Session,
    user: CurrentUser,
) -> dict:
    entity = await entity_for(session, user, entity_id)
    return await chat.conversation_out(session, entity, user, conversation_id)


@router.post(ENTITY + "/conversations/{conversation_id}/messages")
async def post_message(
    entity_id: uuid.UUID,
    conversation_id: uuid.UUID,
    session: Session,
    user: CurrentUser,
    text: Annotated[str, Form(max_length=4000)] = "",
    file: Annotated[UploadFile | None, File()] = None,
    files: Annotated[list[UploadFile] | None, File()] = None,
    think_harder: Annotated[bool, Form()] = False,
) -> dict:
    """Posts text and up to 10 files: `file` (one) and/or repeated `files`.

    Each file becomes its own document and proposal; see chat.post for the
    reply shape. `think_harder` answers a question with the stronger model.
    """
    entity = await entity_for(session, user, entity_id)
    uploads = ([file] if file is not None else []) + (files or [])
    if len(uploads) > chat.MAX_FILES:
        raise RejectionError(
            "too_many_files", f"Attach up to {chat.MAX_FILES} files at a time."
        )
    data = []
    for upload in uploads:
        content = await upload.read(settings.max_upload_bytes + 1)
        if len(content) > settings.max_upload_bytes:
            raise RejectionError("file_too_large", "Files can be up to 10 MB.", 413)
        data.append(content)
    return await chat.post(
        session, entity, user, conversation_id, text, data, think_harder=think_harder
    )


# --- Proposals ----------------------------------------------------------------


@router.get(ENTITY + "/proposals")
async def waiting_proposals(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dict]:
    """Proposals still waiting for a decision, across the User's conversations."""
    entity = await entity_for(session, user, entity_id)
    return await chat.waiting_proposals(session, entity, user)


@router.post(ENTITY + "/proposals/{proposal_id}/confirm")
async def confirm_proposal(
    entity_id: uuid.UUID,
    proposal_id: uuid.UUID,
    body: ConfirmIn,
    session: Session,
    user: CurrentUser,
) -> dict:
    entity = await entity_for(session, user, entity_id)
    return await chat.confirm(session, entity, proposal_id, body.edits)


@router.post(ENTITY + "/proposals/{proposal_id}/discard")
async def discard_proposal(
    entity_id: uuid.UUID,
    proposal_id: uuid.UUID,
    session: Session,
    user: CurrentUser,
) -> dict:
    entity = await entity_for(session, user, entity_id)
    return await chat.discard(session, entity, proposal_id)


# --- Documents ----------------------------------------------------------------


@router.get(ENTITY + "/documents/{document_id}/file")
async def document_file(
    entity_id: uuid.UUID,
    document_id: uuid.UUID,
    session: Session,
    user: CurrentUser,
) -> Response:
    entity = await entity_for(session, user, entity_id)
    document = await session.scalar(
        select(Document).where(
            Document.id == document_id, Document.entity_id == entity.id
        )
    )
    if document is None:
        raise NotFoundError()
    return Response(
        await storage.read(session, document.id),
        media_type=document.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{document.label}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# --- Plans --------------------------------------------------------------------


@router.get(ENTITY + "/plans")
async def list_plans(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dict]:
    entity = await entity_for(session, user, entity_id)
    return [plans.plan_out(p) for p in await plans.plans_of(session, entity.id)]


@router.patch(ENTITY + "/plans/{plan_id}")
async def edit_plan(
    entity_id: uuid.UUID,
    plan_id: uuid.UUID,
    body: PlanEditIn,
    session: Session,
    user: CurrentUser,
) -> dict:
    entity = await entity_for(session, user, entity_id)
    plan = await plans.edit(
        session, entity, plan_id, body.target, body.target_id, body.field, body.value
    )
    return plans.plan_out(plan)


@router.post(ENTITY + "/plans/{plan_id}/confirm")
async def confirm_plan(
    entity_id: uuid.UUID, plan_id: uuid.UUID, session: Session, user: CurrentUser
) -> dict:
    entity = await entity_for(session, user, entity_id)
    return plans.plan_out(await plans.confirm(session, entity, plan_id))


@router.delete(ENTITY + "/plans/{plan_id}", status_code=204)
async def discard_plan(
    entity_id: uuid.UUID, plan_id: uuid.UUID, session: Session, user: CurrentUser
) -> Response:
    entity = await entity_for(session, user, entity_id)
    await plans.discard(session, entity, plan_id)
    return Response(status_code=204)


@router.get(ENTITY + "/coverage")
async def coverage(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dict]:
    entity = await entity_for(session, user, entity_id)
    expenses = await repo.expenses(session, entity.id)
    return [
        plans.coverage_out(p, expenses)
        for p in await plans.plans_of(session, entity.id)
        if p.status == "confirmed"
    ]
