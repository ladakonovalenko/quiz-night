"""WebSocket routes."""

from django.urls import path

from realtime.consumers import GameConsumer

websocket_urlpatterns = [path("ws/games/<str:code>", GameConsumer.as_asgi())]
