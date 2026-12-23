"""R-02 for REST: storage that does not answer is a 503 the app can explain, not a 500."""

import django.db
import pytest
import redis.exceptions
from psycopg_pool import PoolTimeout

from common.errors import exception_handler


@pytest.mark.parametrize(
    "error",
    [
        django.db.OperationalError("could not connect to server"),
        django.db.InterfaceError("connection already closed"),
        PoolTimeout("couldn't get a connection after 3.0 sec"),
        redis.exceptions.ConnectionError("Error 111 connecting"),
        redis.exceptions.TimeoutError("Timeout reading from socket"),
    ],
)
def test_storage_outage_is_a_503_with_a_code(error: Exception) -> None:
    response = exception_handler(error, {})

    assert response is not None
    assert response.status_code == 503
    assert response.data["error"]["code"] == "service_unavailable"
    assert response["Retry-After"] == "3"


def test_a_bug_is_still_left_to_django_as_a_500() -> None:
    assert exception_handler(KeyError("bug"), {}) is None
