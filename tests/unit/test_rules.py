import pytest

from amicus.auth import check_dev_identity
from amicus.config import Settings
from amicus.services.errors import RejectionError
from amicus.services.rules import check_reimbursement, check_visit_amounts


def code(call) -> str:
    with pytest.raises(RejectionError) as error:
        call()
    return error.value.code


def test_reimbursement_may_reach_but_not_pass_what_was_paid():
    check_reimbursement("card", amount_paid=25500, reimbursed=14000, amount=11500)
    assert (
        code(lambda: check_reimbursement("card", 25500, 14000, 11501))
        == "reimbursement_exceeds_paid"
    )


@pytest.mark.parametrize("payment_method", ["hsa", "fsa"])
def test_no_reimbursement_when_paid_from_the_account(payment_method):
    assert code(lambda: check_reimbursement(payment_method, 7500, 0, 1)) == (
        "paid_from_account"
    )


def test_visit_edit_cannot_drop_below_reimbursed():
    check_visit_amounts("card", amount_paid=14000, reimbursed=14000)
    assert code(lambda: check_visit_amounts("card", 13999, 14000)) == (
        "reimbursement_exceeds_paid"
    )
    assert code(lambda: check_visit_amounts("hsa", 14000, 100)) == "paid_from_account"
    check_visit_amounts("hsa", 14000, 0)


def test_dev_identity_only_in_development():
    check_dev_identity(
        Settings(environment="development", dev_user_email="a@example.test")
    )
    check_dev_identity(Settings(environment="production", dev_user_email=""))
    with pytest.raises(RuntimeError):
        check_dev_identity(
            Settings(environment="production", dev_user_email="a@example.test")
        )


def test_production_refuses_to_start_without_sign_in():
    from amicus.auth import check_sign_in

    ready = dict(
        environment="production",
        browser_origin="https://amicus.example.test",
        browser_csrf_secret="x" * 32,
        oidc_issuer="https://issuer.example.test/",
        oidc_client_id="client",
        oidc_allowed_emails=["jordan@example.test"],
    )
    check_sign_in(Settings(**ready))
    check_sign_in(Settings(environment="development"))
    for missing in ("oidc_issuer", "oidc_allowed_emails", "browser_csrf_secret"):
        with pytest.raises(RuntimeError):
            check_sign_in(
                Settings(**{**ready, missing: Settings().model_dump()[missing]})
            )
    with pytest.raises(RuntimeError):
        check_sign_in(
            Settings(**{**ready, "browser_origin": "http://amicus.example.test"})
        )
