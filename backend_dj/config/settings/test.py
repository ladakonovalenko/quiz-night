from .base import *  # noqa: F403
from .base import APP

# The cheapest bcrypt cost: tests create many hosts.
APP.bcrypt_rounds = 4
