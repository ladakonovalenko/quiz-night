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
# HTTPS also where no nginx of ours is in front (Render): HSTS and a redirect from HTTP
# (audit S-04). Health checks and the metrics scraper call the instance over plain HTTP
# inside the private network, so they are exempt from the redirect.
SECURE_HSTS_SECONDS = APP.hsts_seconds
SECURE_HSTS_INCLUDE_SUBDOMAINS = APP.hsts_seconds > 0
SECURE_SSL_REDIRECT = APP.ssl_redirect
SECURE_REDIRECT_EXEMPT = [r"^(health|ready|metrics)$"]
# The HSTS preload list is a commitment of the whole domain, its owner's decision:
# off by default (HSTS_PRELOAD=true to turn on), so its deploy-check reminder is silenced.
SECURE_HSTS_PRELOAD = APP.hsts_preload
SILENCED_SYSTEM_CHECKS = [] if APP.hsts_preload else ["security.W021"]
X_FRAME_OPTIONS = "DENY"
