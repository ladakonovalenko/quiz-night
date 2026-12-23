from io import StringIO

import pytest
from django.core.management import call_command


@pytest.mark.django_db
def test_models_match_migrations() -> None:
    """A model change without a migration would break the next deploy."""
    out = StringIO()
    call_command("makemigrations", "--check", "--dry-run", stdout=out)
    assert "No changes detected" in out.getvalue()


@pytest.mark.django_db(transaction=True)
def test_every_migration_can_be_reversed_and_applied_again() -> None:
    """A deploy that has to be rolled back may need `migrate <app> <previous>`: every
    migration must run backwards (audit Q-01). Ends with everything applied again."""
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    def applied() -> set[tuple[str, str]]:
        executor = MigrationExecutor(connection)
        return {key for key in executor.loader.applied_migrations if key[0] in APPS}

    before = applied()
    assert before
    for app in APPS:  # dependents first
        call_command("migrate", app, "zero", verbosity=0)
    assert applied() == set()
    call_command("migrate", verbosity=0)
    assert applied() == before


APPS = ("games", "quizzes", "accounts")
