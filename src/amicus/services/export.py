"""Download everything an Entity holds: its records as JSON and CSV, and its files.

The zip is built in memory and goes straight to the person's browser; nothing is
kept on the server. Amounts stay integer cents, as stored. Chat history is left
out: each person keeps their own, and it is not a record.
"""

import csv
import datetime as dt
import io
import json
import mimetypes
import re
import time
import uuid
import zipfile
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import audit
from amicus import models as m
from amicus.services import storage

log = structlog.get_logger()

README = """Amicus export

records.json holds every table below; each CSV holds one of them.
Amounts are integer cents (12345 means $123.45). IDs link the tables:
an expense is one provider's claim, visit_id groups claims into a visit,
and payment_allocations say which expenses each payment paid.

documents/ holds each uploaded file, named by its document ID.
Seeded or hand-entered documents have no file.
"""


def _tables(entity_id: uuid.UUID) -> list[tuple[str, Any, Any]]:
    """(name, model, where) for each table, in the order a reader needs them."""
    expenses = select(m.Expense.id).where(m.Expense.entity_id == entity_id)
    plans = select(m.Plan.id).where(m.Plan.entity_id == entity_id)
    payments = select(m.Payment.id).where(m.Payment.entity_id == entity_id)
    return [
        ("providers", m.Provider, m.Provider.entity_id == entity_id),
        ("visits", m.Visit, m.Visit.entity_id == entity_id),
        ("expenses", m.Expense, m.Expense.entity_id == entity_id),
        ("claims", m.Claim, m.Claim.expense_id.in_(expenses)),
        ("service_lines", m.ServiceLine, m.ServiceLine.expense_id.in_(expenses)),
        ("payments", m.Payment, m.Payment.entity_id == entity_id),
        (
            "payment_allocations",
            m.PaymentAllocation,
            m.PaymentAllocation.payment_id.in_(payments),
        ),
        ("reimbursements", m.Reimbursement, m.Reimbursement.expense_id.in_(expenses)),
        ("documents", m.Document, m.Document.entity_id == entity_id),
        ("plans", m.Plan, m.Plan.entity_id == entity_id),
        ("network_tiers", m.NetworkTier, m.NetworkTier.plan_id.in_(plans)),
        ("accumulators", m.Accumulator, m.Accumulator.plan_id.in_(plans)),
        ("cost_shares", m.CostShare, m.CostShare.plan_id.in_(plans)),
        ("plan_deadlines", m.PlanDeadline, m.PlanDeadline.plan_id.in_(plans)),
        ("checkin_answers", m.CheckinAnswer, m.CheckinAnswer.entity_id == entity_id),
    ]


def _plain(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dt.date):  # datetimes too
        return value.isoformat()
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def _csv(columns: list[str], rows: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for row in rows:
        writer.writerow(
            json.dumps(v) if isinstance(v, list | dict) else ("" if v is None else v)
            for v in (row[c] for c in columns)
        )
    return out.getvalue()


def _file_name(document: dict[str, Any]) -> str:
    ext = mimetypes.guess_extension(document["content_type"] or "") or ""
    label = re.sub(r"[^A-Za-z0-9._-]+", "-", document["label"]).strip("-.")[:60]
    stem = label.rsplit(".", 1)[0] if ext and label.endswith(ext) else label
    return f"documents/{document['id']}{'-' + stem if stem else ''}{ext}"


async def build(session: AsyncSession, entity: m.Entity) -> bytes:
    """The Entity's export as a zip. Check the caller may reach the Entity first."""
    start = time.perf_counter()
    records: dict[str, list[dict[str, Any]]] = {}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", README)
        for name, model, where in _tables(entity.id):
            table = model.__table__
            columns = [c.name for c in table.columns]
            result = await session.execute(select(table).where(where))
            rows = [{k: _plain(v) for k, v in r._mapping.items()} for r in result]
            records[name] = rows
            archive.writestr(f"{name}.csv", _csv(columns, rows))
        archive.writestr("records.json", json.dumps(records, indent=2))

        with_files = set(
            await session.scalars(
                select(m.DocumentFile.document_id).where(
                    m.DocumentFile.document_id.in_(
                        select(m.Document.id).where(m.Document.entity_id == entity.id)
                    )
                )
            )
        )
        for document in records["documents"]:
            document_id = uuid.UUID(document["id"])
            if document_id in with_files:
                data = await storage.read(session, document_id)
                archive.writestr(_file_name(document), data)

    audit.record(session, "entity.exported", "entity", entity.id, entity_id=entity.id)
    await session.commit()
    log.info(
        "export.built",
        entity_id=str(entity.id),
        records=sum(len(rows) for rows in records.values()),
        files=len(with_files),
        ms=round((time.perf_counter() - start) * 1000),
    )
    return buffer.getvalue()
