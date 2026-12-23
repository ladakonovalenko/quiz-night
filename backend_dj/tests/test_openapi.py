"""docs/openapi.yaml is the source of the frontend's REST types: it must stay current."""

from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

SCHEMA = Path(__file__).resolve().parents[2] / "docs" / "openapi.yaml"


@pytest.mark.django_db
def test_committed_openapi_schema_is_current() -> None:
    out = StringIO()
    call_command("spectacular", "--validate", stdout=out)
    assert out.getvalue() == SCHEMA.read_text(encoding="utf-8"), (
        "Regenerate: python manage.py spectacular --file ../docs/openapi.yaml, "
        "then in frontend: npm run api:types"
    )
