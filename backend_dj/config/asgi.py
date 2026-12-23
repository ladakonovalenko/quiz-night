"""ASGI entry point: uvicorn config.asgi:application"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
get_asgi_application()  # django.setup() before importing models

from realtime.app import create_app  # noqa: E402

application = create_app()
