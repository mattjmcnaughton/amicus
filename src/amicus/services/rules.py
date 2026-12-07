"""Pure rules for expenses and reimbursements. Amounts are integer cents."""

from amicus.services.errors import RejectionError

PAID_FROM_ACCOUNT = ("hsa", "fsa")


def check_reimbursement(
    payment_method: str, amount_paid: int, reimbursed: int, amount: int
):
    """Reject a reimbursement that the expense cannot take.

    `reimbursed` is what the expense's other reimbursements already total.
    """
    if payment_method in PAID_FROM_ACCOUNT:
        raise RejectionError(
            "paid_from_account",
            "This expense was paid directly from an HSA or FSA, so there is nothing"
            " to reimburse.",
        )
    if amount <= 0:
        raise RejectionError("amount_not_positive", "Enter an amount above zero.")
    if reimbursed + amount > amount_paid:
        raise RejectionError(
            "reimbursement_exceeds_paid",
            "You can't reimburse more than you paid for this expense.",
        )


def check_visit_amounts(payment_method: str, amount_paid: int, reimbursed: int) -> None:
    """Reject an expense edit that would leave existing reimbursements invalid."""
    if reimbursed and payment_method in PAID_FROM_ACCOUNT:
        raise RejectionError(
            "paid_from_account",
            "Remove this expense's reimbursements before marking it paid from an"
            " HSA or FSA.",
        )
    if reimbursed > amount_paid:
        raise RejectionError(
            "reimbursement_exceeds_paid",
            "The amount paid can't be less than what has already been reimbursed.",
        )
