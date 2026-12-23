from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from common import __version__
from common.runtime import runtime_of


class HealthView(APIView):
    """GET /health: is the process up? No database query (load balancers call it often)."""

    def get(self, request: Request) -> Response:
        settings = runtime_of(request).settings
        return Response({"status": "ok", "version": __version__, "env": settings.app_env})
