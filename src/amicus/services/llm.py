"""Model calls: the deterministic stub, or OpenRouter on the User's own key.

Every OpenRouter request is routed only to zero-data-retention endpoints with
data collection denied. A PDF's own text layer is read locally
(services/pdf_pages.py) and the model gets that text, page by page; only pages
without a text layer (scans, photos) go to it as a PDF of just those pages, read
by the model itself (the native engine), never by a separate parsing service.
Images go downscaled (storage.for_model). Prompts, documents and replies are
never logged; logs carry the operation, status, counts and timing only.

Long documents are read in chunks of pages: at most CHUNK_PAGES pages and about
CHUNK_CHARS characters of page text each (about 7,500 tokens; a page longer
than that goes alone), at most PARALLEL_CHUNKS at a time. The chunks' expenses
are joined, one per claim number, and an evidence page outside the pages a
chunk was given is dropped rather than trusted. pdf_pages.MAX_PAGES bounds the
number of chunks.

An SBC is read one page per chunk instead: it is short, but the reply (every
cost-sharing row and limit, each with its evidence) is long, and replying is
what takes the time. Rows a page break splits are joined by their key.
"""

import asyncio
import base64
import json
import time
from typing import Any

import httpx
import structlog
from pydantic import BaseModel, SecretStr, ValidationError

from amicus.config import settings
from amicus.services import pdf_pages, storage, stub_model
from amicus.services.errors import RejectionError
from amicus.services.extraction_schema import (
    Evidence,
    ExtractedExpense,
    ExtractedPlan,
    Extraction,
)

log = structlog.get_logger()
STUB = "stub"
PROVIDER = {"zdr": True, "data_collection": "deny"}
# Tests replace this with an httpx.MockTransport.
transport: httpx.AsyncBaseTransport | None = None
# Measured on gpt-6-luna with a synthetic 100-page EOB: a 20-page chunk took up
# to 66 s (the reply, with evidence, dominates), so chunks stay small and run
# together to keep each request well inside the timeout.
CHUNK_PAGES = 10
CHUNK_CHARS = 30_000
PARALLEL_CHUNKS = 8
# Every SBC carries this title (45 CFR 147.200). Measured on gpt-6-luna with the
# synthetic 2-page SBC: one call took 48-57 s (9-10k reply tokens), and one
# unusable reply doubled it.
SBC_TITLE = "summary of benefits and coverage"

EXTRACT_PROMPT = """You read one health document (a bill, receipt, explanation of
benefits, summary of benefits and coverage, or evidence of coverage) and return
JSON matching the schema. Amounts are integer cents. Leave anything the document
does not state as null; never guess and never use zero for unknown. For each
value you fill, add an evidence entry under the same field name with the 1-based
page, the exact quoted text and a confidence from 0 to 1. The document may come
as its text, each page labelled "Page N:"; cite those page numbers. Pages
without text come as an attached PDF, with the page numbers they have in the
document; cite those. Put expense facts in `expenses` and plan facts in `plan`.
An EOB or statement often lists several claims (different providers or dates of
service, each with its own claim number): add one `expenses` entry per claim,
each with its own claim number, amounts and service lines. A bill or receipt
for one visit is one entry. People are first names only. Use the terms
of the CMS uniform glossary: billed amount, allowed amount, plan paid, amount
applied to the deductible, and patient responsibility (what the plan says the
patient owes, such as "You owe" on an EOB). Fill amount paid only when the
document shows a payment was made; patient responsibility is not a payment.
Coverage is covered, self_pay or excluded; network status applies only to
covered care. The document may be a screenshot of an insurer's member portal or
a phone photo; read it the same way. When an EOB or itemized bill lists
services, add one entry per row to that claim's `service_lines`, in order, with
its description, date, units and that row's amounts; leave service lines empty
when no rows are listed. Copy each row's codes exactly as printed, into their
own fields: the CPT or HCPCS procedure code in `code`, modifiers printed with it
(the 25 in "99213-25") in `modifiers`, a facility's revenue code in
`revenue_code`, ICD-10-CM diagnosis codes for the row (or, when listed once,
for its claim) in `diagnosis_codes`, and the place of service in
`place_of_service`. Never infer, complete or correct a code the document does
not print; leave it out. Copy the provider's
NPI and address only when printed. An appointment confirmation or reminder is
document type appointment, and an after-visit
summary is visit_summary: put the visit in `visit` (date, patient, provider, a
short summary of the care, its category, and the time or preparation in note),
and add expenses only for charges it shows. In a plan's `accumulators`,
`cost_shares` and `deadlines`, give each row one evidence entry, keyed "row",
quoting that row once. Put the plan's claim
number from an EOB in that entry's `claim.claim_number`. The summary explains in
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
        base_url=settings.openrouter_api_url, transport=transport, timeout=120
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


async def _complete(key: SecretStr, body: dict, model: str | None = None) -> dict:
    start = time.perf_counter()
    try:
        async with _client() as client:
            response = await client.post(
                "/chat/completions",
                json={
                    **body,
                    "model": model or settings.model,
                    "provider": PROVIDER,
                },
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


def _pdf_part(data: bytes) -> dict:
    encoded = base64.b64encode(data).decode()
    return {
        "type": "file",
        "file": {
            "filename": "document.pdf",
            "file_data": f"data:application/pdf;base64,{encoded}",
        },
    }


def _image_part(data: bytes) -> dict:
    encoded = base64.b64encode(storage.for_model(data)).decode()
    return {
        "type": "image_url",
        "image_url": {"url": f"data:image/jpeg;base64,{encoded}"},
    }


def chunks(texts: list[str]) -> list[list[int]]:
    """The document's 1-based pages, in order, in chunks read one call each."""
    per_chunk = 1 if texts and SBC_TITLE in texts[0].casefold() else CHUNK_PAGES
    out: list[list[int]] = [[]]
    size = 0
    for page, text in enumerate(texts, 1):
        chars = len(text) if pdf_pages.has_text(text) else 0
        if out[-1] and (len(out[-1]) >= per_chunk or size + chars > CHUNK_CHARS):
            out.append([])
            size = 0
        out[-1].append(page)
        size += chars
    return out


def _chunk_parts(
    data: bytes, texts: list[str], pages: list[int], chunked: bool
) -> list[dict]:
    """A chunk's pages as the model reads them: text pages as text, the rest as a
    PDF of just those pages (the whole file when that is every page)."""
    written = [p for p in pages if pdf_pages.has_text(texts[p - 1])]
    scanned = [p for p in pages if p not in written]
    lines = []
    if chunked:
        lines.append(
            f"These are pages {pages[0]}-{pages[-1]} of a {len(texts)}-page "
            "document; other requests read the rest. Report what these pages "
            "show, including a claim that starts or continues here."
        )
    lines += [f"Page {p}:\n{texts[p - 1].strip()}" for p in written]
    if scanned:
        lines.append(
            "Pages without a text layer are attached as a PDF holding document "
            f"pages {', '.join(map(str, scanned))}, in that order."
        )
    parts: list[dict] = [{"type": "text", "text": "\n\n".join(lines)}] if lines else []
    if scanned:
        whole = len(scanned) == len(texts)
        parts.append(_pdf_part(data if whole else pdf_pages.subset(data, scanned)))
    return parts


async def _read(key: SecretStr, parts: list[dict]) -> Extraction:
    schema = Extraction.model_json_schema()
    prompt = EXTRACT_PROMPT
    response_format: dict[str, Any] = {
        "type": "json_schema",
        "json_schema": {
            "name": "extraction",
            # OpenAI treats a schema as strict unless told otherwise, and
            # strict mode refuses this one (evidence is a free-form map);
            # pydantic validates the reply instead.
            "strict": False,
            "schema": schema,
        },
    }
    if settings.model.startswith("anthropic/"):
        # Claude's enforced schemas (Vertex and Bedrock, its zero-retention
        # endpoints) stop most replies mid-JSON with schema_enforcement_failed
        # on those evidence maps. Measured on claude-sonnet-5.6 with the 3-claim
        # EOB: 12 of 12 replies were valid with the schema in the prompt instead.
        prompt += "\n\nReturn only the JSON object, matching this JSON Schema:\n"
        prompt += json.dumps(schema)
        response_format = {"type": "json_object"}
    body: dict[str, Any] = {
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": parts},
        ],
        "response_format": response_format,
        # OpenRouter holds credit for the longest reply a request allows. Left
        # unset, that is $1.28 per request on claude-sonnet-5.6, and the 8
        # chunks of a long PDF were refused as no credit on a key with $4
        # left. Replies measured up to 10k tokens.
        "max_tokens": 16_000,
    }
    if any(part["type"] == "file" for part in parts):
        body["plugins"] = [{"id": "file-parser", "pdf": {"engine": "native"}}]
    # One retry: a long document is several requests, and one unusable reply
    # shouldn't refuse the whole document.
    for attempt in (1, 2):
        reply = await _complete(key, body)
        try:
            content = reply["choices"][0]["message"]["content"]
            return Extraction.model_validate(json.loads(content))
        except (KeyError, IndexError, TypeError, ValueError, ValidationError):
            log.warning("extraction_unreadable", attempt=attempt)
    raise RejectionError(
        "extraction_unreadable",
        "The model's reading of this document could not be used. Try again.",
        502,
    )


def _drop_other_pages(model: BaseModel, pages: set[int]) -> None:
    """Evidence citing a page this chunk was not given is unknown, not trusted."""
    for name in type(model).model_fields:
        value = getattr(model, name)
        items = (
            value.values()
            if isinstance(value, dict)
            else value
            if isinstance(value, list)
            else [value]
        )
        for item in items:
            if isinstance(item, Evidence):
                if item.page not in pages:
                    item.page = None
            elif isinstance(item, BaseModel):
                _drop_other_pages(item, pages)


def _combine[M: BaseModel](a: M, b: M) -> M:
    """`a` with what only `b` states: lists joined, evidence added, else a's."""
    values: dict[str, Any] = {}
    for name in type(a).model_fields:
        x, y = getattr(a, name), getattr(b, name)
        if isinstance(x, list):
            values[name] = x + y
        elif isinstance(x, dict):
            values[name] = {**y, **x}
        elif isinstance(x, BaseModel) and isinstance(y, BaseModel):
            values[name] = _combine(x, y)
        else:
            values[name] = y if x is None else x
    return a.model_copy(update=values)


def _claim_number(found: ExtractedExpense) -> str | None:
    number = found.claim.claim_number if found.claim else None
    return number.strip().upper() if number and number.strip() else None


def _join_plan(plan: ExtractedPlan) -> ExtractedPlan:
    """One row per key: a row two chunks report (a page break splits it, or a
    later page repeats it) is joined, the earlier page's values first."""

    def joined[M: BaseModel](rows: list[M], key) -> list[M]:
        out: dict[Any, M] = {}
        for row in rows:
            k = key(row)
            out[k] = _combine(out[k], row) if k in out else row
        return list(out.values())

    return plan.model_copy(
        update={
            "covered_members": list(dict.fromkeys(plan.covered_members)),
            "accumulators": joined(
                plan.accumulators, lambda a: (a.tier, a.kind, a.scope)
            ),
            "cost_shares": joined(plan.cost_shares, lambda c: (c.tier, c.category)),
            "deadlines": joined(plan.deadlines, lambda d: d.kind),
        }
    )


def merge(readings: list[Extraction]) -> Extraction:
    """One document's chunk readings as one: an expense per claim number."""
    main = next((r for r in readings if r.document_type != "other"), readings[0])
    expenses: list[ExtractedExpense] = []
    by_number: dict[str, int] = {}
    plan = None
    visit = None
    for reading in readings:
        for found in reading.expenses:
            number = _claim_number(found)
            if number is not None and number in by_number:
                at = by_number[number]
                expenses[at] = _combine(expenses[at], found)
                continue
            if number is not None:
                by_number[number] = len(expenses)
            expenses.append(found)
        if reading.plan is not None:
            plan = reading.plan if plan is None else _combine(plan, reading.plan)
        if reading.visit is not None:
            visit = reading.visit if visit is None else _combine(visit, reading.visit)
    return Extraction(
        document_type=main.document_type,
        summary=main.summary,
        expenses=expenses,
        plan=_join_plan(plan) if plan is not None else None,
        visit=visit,
    )


async def extract(
    key: SecretStr | None,
    data: bytes,
    content_type: str,
    original: bytes | None = None,
    pages: list[str] | None = None,
) -> Extraction:
    """Reads the stored document `data` (images already stripped of metadata).

    `pages` is a PDF's text layer, page by page, as storage read it (read again
    when not given). `original` is the upload as sent. Only the stub reads it,
    because the synthetic screenshots carry their text in a metadata field that
    storage strips (see stub_model); it is never sent to a model.
    """
    if settings.model == STUB:
        return stub_model.extract(data, content_type, original)
    assert key is not None
    if content_type != "application/pdf":
        return await _read(key, [_image_part(data)])
    texts = pages if pages is not None else pdf_pages.page_texts(data)
    groups = chunks(texts)
    limit = asyncio.Semaphore(PARALLEL_CHUNKS)

    async def read(group: list[int]) -> Extraction:
        async with limit:
            reading = await _read(
                key, _chunk_parts(data, texts, group, len(groups) > 1)
            )
        _drop_other_pages(reading, set(group))
        return reading

    readings = await asyncio.gather(*(read(group) for group in groups))
    log.info(
        "extraction_read",
        pages=len(texts),
        scanned=sum(1 for t in texts if not pdf_pages.has_text(t)),
        chunks=len(groups),
    )
    return merge(list(readings))


SEARCH_PROMPT = """Search the web exactly once for the text you are given, as \
written, then reply with the single word done. Do not search for anything else."""


async def search_web(key: SecretStr | None, query: str) -> list[dict[str, Any]]:
    """One Exa search through OpenRouter's web search server tool, as Accanto
    does it: a request of its own whose only input is the query, on the User's
    key and the default model. Zero-data-retention routing covers that model,
    not Exa, which keeps the query under its own terms (see web_search). The
    results are read from the reply's url_citation annotations, not its text."""
    if settings.model == STUB:
        return stub_model.search_web(query)
    assert key is not None
    reply = await _complete(
        key,
        {
            "messages": [
                {"role": "system", "content": SEARCH_PROMPT},
                {"role": "user", "content": query},
            ],
            "tools": [
                {
                    "type": "openrouter:web_search",
                    "parameters": {
                        "engine": "exa",
                        "max_uses": 1,
                        "max_results": 4,
                        "max_characters": 1200,
                    },
                }
            ],
            # Measured on gpt-6-luna: the reply is "done" in about 30 tokens.
            "max_tokens": 200,
        },
    )
    try:
        annotations = reply["choices"][0]["message"].get("annotations") or []
        return [
            a["url_citation"]
            for a in annotations
            if a.get("type") == "url_citation"
            and isinstance(a.get("url_citation"), dict)
        ]
    except (KeyError, IndexError, TypeError, AttributeError):
        raise _failed(502) from None


async def chat_turn(
    key: SecretStr | None,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    final: bool = False,
    think_harder: bool = False,
) -> dict[str, Any]:
    """One assistant turn: either tool calls or the reply. `final` forbids tools,
    so the model must answer with what it has read. `think_harder` asks the
    stronger model, on the same key and zero-data-retention routing. Its
    endpoints (Vertex and Bedrock for Claude) accept tool_choice none and auto
    only."""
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
        settings.think_harder_model if think_harder else None,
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
