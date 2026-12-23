from .base import *  # noqa: F403

# Fast password hashing in tests (bcrypt rounds come from AppSettings in tests).
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
