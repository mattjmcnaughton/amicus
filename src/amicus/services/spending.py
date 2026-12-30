"""What each person and the family spent on care by month, beside national benchmarks.

Out of pocket is what left the family's pocket: amount paid, net of insurance
reimbursements already received. HSA and FSA money counts, since it is the
family's own. Total adds what the plan paid, so it is the cost of the care; it
undercounts expenses still waiting for an EOB. Both go by date of service.

The benchmarks are survey-weighted percentiles from AHRQ's Medical Expenditure
Panel Survey (scripts/meps_benchmarks.py), which measures the same two things
and leaves premiums out, as Amicus does.
"""

import datetime as dt
import json
import uuid
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from amicus import dtos
from amicus.models import Expense, User
from amicus.repositories import ledger as repo
from amicus.services import ledger

BENCHMARKS = Path(__file__).with_name("meps_2023.json")
FAMILY_SIZES = ("1", "2", "3", "4+")


@cache
def benchmarks() -> dict[str, Any]:
    return json.loads(BENCHMARKS.read_text())


@dataclass
class Spent:
    out_of_pocket: list[int] = field(default_factory=lambda: [0] * 12)
    total: list[int] = field(default_factory=lambda: [0] * 12)

    def add(self, month: int, out_of_pocket: int, total: int) -> None:
        self.out_of_pocket[month - 1] += out_of_pocket
        self.total[month - 1] += total


def out_of_pocket(v: Expense) -> int:
    received = sum(
        r.amount for r in v.reimbursements if r.source == "insurance" and not r.pending
    )
    return max(0, v.amount_paid - received)


def by_month(
    expenses: list[Expense], people: list[str], year: int
) -> tuple[dict[str, Spent], int]:
    """Spending by person and month in `year`, and how many lack a plan paid figure."""
    spent = {name: Spent() for name in people}
    waiting = 0
    for v in expenses:
        if v.date.year != year:
            continue
        own = out_of_pocket(v)
        spent.setdefault(v.patient, Spent()).add(
            v.date.month, own, own + (v.plan_paid or 0)
        )
        if v.coverage == "covered" and v.plan_paid is None:
            waiting += 1
    return spent, waiting


def rank(cents: int, summary: dict[str, Any]) -> int | None:
    """Roughly what share of people (or families) spent less in a year, from 0 to 99.

    Interpolates between the published percentiles; None when nothing was spent,
    because the many people who spend nothing share every rank below the first
    non-zero percentile.
    """
    if cents <= 0:
        return None
    points = [(0, summary["share_zero"] * 100)] + [
        (value, int(p)) for p, value in summary["percentiles"].items() if value > 0
    ]
    for (lo_v, lo_p), (hi_v, hi_p) in zip(points, points[1:], strict=False):
        if cents < hi_v:
            return int(lo_p + (hi_p - lo_p) * (cents - lo_v) / (hi_v - lo_v))
    return points[-1][1]


def family_size_band(size: int) -> str:
    return FAMILY_SIZES[min(max(size, 1), 4) - 1]


def years_with_spending(expenses: list[Expense], today: dt.date) -> list[int]:
    return sorted({v.date.year for v in expenses} | {today.year}, reverse=True)


async def spending_for(
    session: AsyncSession, user: User, entity_id: uuid.UUID, year: int, today: dt.date
) -> dtos.SpendingOut:
    entity = await ledger.entity_for(session, user, entity_id)
    expenses = await repo.expenses(session, entity.id)
    spent, waiting = by_month(expenses, entity.people, year)
    data = benchmarks()
    person = data["person"]["all"]
    size = len(spent)
    family = data["family"]["by_size"][family_size_band(size)]

    def series(name: str, s: Spent, bench: dict[str, Any]) -> dtos.SpendingSeriesOut:
        return dtos.SpendingSeriesOut(
            name=name,
            out_of_pocket=s.out_of_pocket,
            total=s.total,
            out_of_pocket_rank=rank(sum(s.out_of_pocket), bench["out_of_pocket"]),
            total_rank=rank(sum(s.total), bench["total"]),
        )

    everyone = (
        Spent(
            [
                sum(m)
                for m in zip(*(s.out_of_pocket for s in spent.values()), strict=True)
            ],
            [sum(m) for m in zip(*(s.total for s in spent.values()), strict=True)],
        )
        if spent
        else Spent()
    )

    def benchmark(label: str, bench: dict[str, Any]) -> dtos.BenchmarkOut:
        return dtos.BenchmarkOut(
            label=label,
            out_of_pocket=dtos.DistributionOut(**_distribution(bench["out_of_pocket"])),
            total=dtos.DistributionOut(**_distribution(bench["total"])),
        )

    return dtos.SpendingOut(
        year=year,
        years=years_with_spending(expenses, today),
        months_elapsed=12
        if year < today.year
        else (today.month if year == today.year else 0),
        people=[series(name, s, person) for name, s in spent.items()],
        family=series("Everyone", everyone, family) if size > 1 else None,
        person_benchmark=benchmark("people", person),
        family_benchmark=benchmark(f"families of {family_size_band(size)}", family)
        if size > 1
        else None,
        waiting_for_eob=waiting,
        source=data["source"],
        source_url=data["url"],
        source_year=data["year"],
    )


def _distribution(summary: dict[str, Any]) -> dict[str, Any]:
    return {
        "mean": summary["mean"],
        "share_zero": summary["share_zero"],
        "percentiles": {int(p): v for p, v in summary["percentiles"].items()},
    }
