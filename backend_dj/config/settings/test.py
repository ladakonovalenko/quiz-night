from .base import *  # noqa: F403
from .base import APP

# The cheapest bcrypt cost: tests create many hosts.
APP.bcrypt_rounds = 4

# The same secret as tests/conftest.py TEST_JWT_SECRET: simplejwt reads Django settings.
SIMPLE_JWT = {**SIMPLE_JWT, "SIGNING_KEY": "test-secret-test-secret-test-secret"}  # noqa: F405

# Close database connections after every request: test threads come and go, and
# pytest-django cannot drop the test database while connections stay open.
DATABASES["default"]["CONN_MAX_AGE"] = 0  # noqa: F405

# Tasks run immediately in the calling thread; .delay() needs no broker in tests.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
