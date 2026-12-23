from .base import *  # noqa: F403
from .base import APP

if APP.app_env != "prod":
    raise RuntimeError("config.settings.prod needs APP_ENV=prod")

DEBUG = False
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
CSRF_TRUSTED_ORIGINS = APP.frontend_origins
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
