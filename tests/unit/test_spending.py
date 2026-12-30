from datetime import date

from amicus.models import Expense, Reimbursement
from amicus.services.spending import benchmarks, by_month, family_size_band, rank

# A fifth spend nothing, so ranks below 20 never apply.
SKEWED = {
    "share_zero": 0.2,
    "percentiles": {
        "10": 0,
        "20": 0,
        "30": 1000,
        "50": 5000,
        "90": 20000,
        "99": 100000,
    },
}


def test_rank_interpolates_between_published_percentiles():
    assert rank(0, SKEWED) is None
    assert rank(500, SKEWED) == 25  # halfway from nobody's zero to the 30th
    assert rank(5000, SKEWED) == 50
    assert rank(10000, SKEWED) == 63  # a third of the way from the 50th to the 90th
    assert rank(10**7, SKEWED) == 99


def expense(day, patient, paid, plan_paid=None, method="card", reimbursements=()):
    return Expense(
        date=day,
        patient=patient,
        amount_paid=paid,
        plan_paid=plan_paid,
        payment_method=method,
        coverage="covered",
        reimbursements=list(reimbursements),
    )


def test_out_of_pocket_is_net_of_insurance_received_and_counts_hsa_money():
    expenses = [
        expense(
            date(2026, 3, 9),
            "Casey",
            20000,
            plan_paid=5000,
            reimbursements=[
                Reimbursement(source="insurance", amount=6000, pending=False),
                Reimbursement(source="insurance", amount=1000, pending=True),
                Reimbursement(source="fsa", amount=4000, pending=False),
            ],
        ),
        expense(date(2026, 3, 20), "Robin", 7500, method="hsa"),
        expense(date(2025, 12, 31), "Casey", 99900, plan_paid=0),
    ]
    spent, waiting = by_month(expenses, ["Jordan", "Casey", "Robin"], 2026)
    assert spent["Casey"].out_of_pocket[2] == 14000
    assert spent["Casey"].total[2] == 19000
    assert spent["Robin"].out_of_pocket[2] == 7500
    assert sum(spent["Jordan"].out_of_pocket) == 0
    assert waiting == 1  # Robin's claim has no plan paid figure yet


def test_benchmarks_cover_every_family_size_and_match_meps():
    data = benchmarks()
    assert family_size_band(0) == "1" and family_size_band(7) == "4+"
    assert set(data["family"]["by_size"]) == {"1", "2", "3", "4+"}
    # Peterson-KFF: roughly 14% of people had no health spending in 2023.
    assert 0.13 < data["person"]["all"]["total"]["share_zero"] < 0.15
