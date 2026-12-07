"""Pure rules for visits and reimbursements. Amounts are integer cents."""

from amicus.services.errors import RejectionError

PAID_FROM_ACCOUNT = ("hsa", "fsa")


def check_reimbursement(paid_with: str, you_paid: int, reimbursed: int, amount: int):
    """Reject a reimbursement that the visit cannot take.

    `reimbursed` is what the visit's other reimbursements already total.
    """
    if paid_with in PAID_FROM_ACCOUNT:
        raise RejectionError(
            "paid_from_account",
            "This visit was paid directly from an HSA or FSA, so there is nothing"
            " to reimburse.",
        )
    if amount <= 0:
        raise RejectionError("amount_not_positive", "Enter an amount above zero.")
    if reimbursed + amount > you_paid:
        raise RejectionError(
            "reimbursement_exceeds_paid",
            "You can't reimburse more than you paid for this visit.",
        )


def check_visit_amounts(paid_with: str, you_paid: int, reimbursed: int) -> None:
    """Reject a visit edit that would leave existing reimbursements invalid."""
    if reimbursed and paid_with in PAID_FROM_ACCOUNT:
        raise RejectionError(
            "paid_from_account",
            "Remove this visit's reimbursements before marking it paid from an"
            " HSA or FSA.",
        )
    if reimbursed > you_paid:
        raise RejectionError(
            "reimbursement_exceeds_paid",
            "What you paid can't be less than what has already been reimbursed.",
        )
