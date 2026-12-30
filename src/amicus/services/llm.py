"""Model calls: the deterministic stub, or OpenRouter on the User's own key.

Every OpenRouter request is routed only to zero-data-retention endpoints with
data collection denied, and PDFs are read by the model itself (the native
engine), never by a separate parsing service. Prompts, documents and replies
are never logged; logs carry the operation, status and timing only.
"""

import base64
import json
import time
from typing import Any

import httpx
import structlog
from pydantic import SecretStr, ValidationError

from amicus.config import settings
from amicus.services import stub_model
from amicus.services.errors import RejectionError
from amicus.services.extraction_schema import Extraction

log = structlog.get_logger()
STUB = "stub"
PROVIDER = {"zdr": True, "data_collection": "deny"}
# Tests replace this with an httpx.MockTransport.
transport: httpx.AsyncBaseTransport | None = None

EXTRACT_PROMPT = """You read one health document (a bill, receipt, explanation of
benefits, summary of benefits and coverage, or evidence of coverage) and return
JSON matching the schema. Amounts are integer cents. Leave anything the document
does not state as null; never guess and never use zero for unknown. For each
value you fill, add an evidence entry under the same field name with the 1-based
page, the exact quoted text and a confidence from 0 to 1. Put expense facts in
`expense` and plan facts in `plan`. People are first names only. Use the terms
of the CMS uniform glossary: billed amount, allowed amount, plan paid, amount
applied to the deductible, and patient responsibility (what the plan says the
patient owes, such as "You owe" on an EOB). Fill amount paid only when the
document shows a payment was made; patient responsibility is not a payment.
Coverage is covered, self_pay or excluded; network status applies only to
covered care. The document may be a screenshot of an insurer's member portal or
a phone photo; read it the same way. When an EOB or itemized bill lists
services, add one entry per row to `expense.service_lines`, in order, with its
code (CPT, HCPCS or revenue code), description, date, units and that row's
amounts; leave service lines empty when no rows are listed. Put the plan's claim
number from an EOB in `expense.claim.claim_number`. The summary explains in
plain language, using those terms, what the document says and what, if
anything, the patient owes. You only propose; a
person confirms."""


def provider_label() -> str:
    if settings.model == STUB:
        return "Deterministic test model (nothing leaves Amicus)"
    return f"{settings.model} through OpenRouter, zero-data-retention endpoints only"


def check_startup() -> None:
    """The stub reads only synthetic fixtures; it must never serve real users."""
    if settings.model == STUB and settings.environment == "production":
        raise RuntimeError("MODEL=stub is for development and tests only")


def _client() -> httpx.AsyncClient:
    if transport is None and not settings.allow_model_requests:
        raise RejectionError(
            "model_requests_disabled", "Model requests are turned off here.", 503
        )
    return httpx.AsyncClient(
        base_url=settings.openrouter_api_url, transport=transport, timeout=90
    )


def _failed(status: int) -> RejectionError:
    if status in (401, 403):
        return RejectionError(
            "model_key_rejected", "OpenRouter rejected your key.", 422
        )
    if status == 402:
        return RejectionError(
            "model_key_no_credit", "Your OpenRouter key has no credit left.", 422
        )
    return RejectionError(
        "model_unavailable", "The model could not be reached. Try again.", 502
    )


async def check_key(key: SecretStr) -> None:
    """Prove OpenRouter accepts the key; this reads its status and bills nothing."""
    try:
        async with _client() as client:
            response = await client.get(
                "/key", headers={"Authorization": f"Bearer {key.get_secret_value()}"}
            )
    except httpx.HTTPError:
        raise _failed(502) from None
    log.info("model_key_check", status=response.status_code)
    if response.status_code != 200:
        raise _failed(response.status_code)


async def _complete(key: SecretStr, body: dict) -> dict:
    start = time.perf_counter()
    try:
        async with _client() as client:
            response = await client.post(
                "/chat/completions",
                json={**body, "model": settings.model, "provider": PROVIDER},
                headers={"Authorization": f"Bearer {key.get_secret_value()}"},
            )
    except httpx.HTTPError:
        log.warning("model_call", status="unreachable")
        raise _failed(502) from None
    log.info(
        "model_call",
        status=response.status_code,
        ms=round((time.perf_counter() - start) * 1000),
    )
    if response.status_code != 200:
        raise _failed(response.status_code)
    return response.json()


def _file_part(data: bytes, content_type: str) -> dict:
    encoded = base64.b64encode(data).decode()
    if content_type == "application/pdf":
        return {
            "type": "file",
            "file": {
                "filename": "document.pdf",
                "file_data": f"data:application/pdf;base64,{encoded}",
            },
        }
    return {
        "type": "image_url",
        "image_url": {"url": f"data:{content_type};base64,{encoded}"},
    }


async def extract(
    key: SecretStr | None,
    data: bytes,
    content_type: str,
    original: bytes | None = None,
) -> Extraction:
    """Reads the stored document `data` (images already stripped of metadata).

    `original` is the upload as sent. Only the stub reads it, because the
    synthetic screenshots carry their text in a metadata field that storage
    strips (see stub_model); it is never sent to a model.
    """
    if settings.model == STUB:
        return stub_model.extract(data, content_type, original)
    assert key is not None
    reply = await _complete(
        key,
        {
            "messages": [
                {"role": "system", "content": EXTRACT_PROMPT},
                {"role": "user", "content": [_file_part(data, content_type)]},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "extraction",
                    "schema": Extraction.model_json_schema(),
                },
            },
            "plugins": [{"id": "file-parser", "pdf": {"engine": "native"}}],
        },
    )
    try:
        content = reply["choices"][0]["message"]["content"]
        return Extraction.model_validate(json.loads(content))
    except (KeyError, IndexError, TypeError, ValueError, ValidationError):
        log.warning("extraction_unreadable")
        raise RejectionError(
            "extraction_unreadable",
            "The model's reading of this document could not be used. Try again.",
            502,
        ) from None


async def chat_turn(
    key: SecretStr | None,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    final: bool = False,
) -> dict[str, Any]:
    """One assistant turn: either tool calls or the reply. `final` forbids tools,
    so the model must answer with what it has read."""
    if settings.model == STUB:
        return stub_model.chat_turn(messages)
    assert key is not None
    reply = await _complete(
        key,
        {
            "messages": messages,
            "tools": tools,
            "tool_choice": "none" if final else "auto",
            "max_tokens": 1200,
        },
    )
    try:
        message = reply["choices"][0]["message"]
        return {
            "content": str(message.get("content") or ""),
            "tool_calls": [
                {
                    "id": str(c["id"]),
                    "type": "function",
                    "function": {
                        "name": str(c["function"]["name"]),
                        "arguments": str(c["function"].get("arguments") or "{}"),
                    },
                }
                for c in message.get("tool_calls") or []
            ],
        }
    except (KeyError, IndexError, TypeError, AttributeError):
        raise _failed(502) from None
