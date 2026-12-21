"""The test setup itself: a missing Redis must not turn CI green by skipping tests."""

import pytest

from tests.conftest import redis_missing


def test_missing_redis_fails_the_test_when_required() -> None:
    with pytest.raises(pytest.fail.Exception, match="REQUIRE_REDIS=1"):
        redis_missing(required=True)


def test_missing_redis_skips_the_test_locally() -> None:
    with pytest.raises(pytest.skip.Exception, match="not reachable"):
        redis_missing(required=False)
