"""Celery: background tasks (reports after a game, cleaning up stale games).

    celery -A config worker --loglevel=info          # runs the tasks
    celery -A config beat --loglevel=info            # puts the periodic ones in the queue

Redis is the broker (the same server as the game state, see CELERY_BROKER_URL).
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("quiz_night")
# Every CELERY_* Django setting configures Celery (CELERY_BROKER_URL -> broker_url ...).
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
