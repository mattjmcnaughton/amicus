from amicus import audit
from amicus.models import AuditEvent, Base


def test_every_model_is_logged_or_says_why_not():
    """A new table must be logged, folded into its record, or say why not."""
    classified = {*audit.LOGGED, *audit.FOLDED, *audit.NOT_LOGGED, AuditEvent}
    models = {mapper.class_ for mapper in Base.registry.mappers}
    assert models - classified == set()
