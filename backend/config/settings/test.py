from common.app_settings import database_config

from .base import *  # noqa: F403
from .base import APP

# The test client calls http://test: the developer's own .env (scripts/make_env.py writes
# ALLOWED_HOSTS=localhost,127.0.0.1) must not make every request a 400. Tests that check
# the host rules set ALLOWED_HOSTS themselves.
ALLOWED_HOSTS = ["*"]

# The cheapest bcrypt cost: tests create many hosts.
APP.bcrypt_rounds = 4

# The same secret as tests/conftest.py TEST_JWT_SECRET: simplejwt reads Django settings.
SIMPLE_JWT = {**SIMPLE_JWT, "SIGNING_KEY": "test-secret-test-secret-test-secret"}  # noqa: F405

# No pool and no persistent connections: test threads come and go, and pytest-django
# cannot drop the test database while connections stay open.
DATABASES["default"] = database_config(APP.database_url)  # noqa: F405

# Tasks run immediately in the calling thread; .delay() needs no broker in tests.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
