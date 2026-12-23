"""Games: host endpoints (token required) and public endpoints (room code only)."""

import logging
from typing import Any

from asgiref.sync import async_to_sync
from django.db import connection as db_connection
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from common.errors import conflict
from common.runtime import runtime_of
from common.throttling import JoinThrottle, LookupThrottle
from common.views_base import HostView, validated
from games import services
from games.models import GameReport, GameStatus
from games.serializers import (
    GameCreatedSerializer,
    GameCreateSerializer,
    GamePublicInfoSerializer,
    GameSerializer,
    ScreenTokenSerializer,
    TeamJoinResponseSerializer,
    TeamJoinSerializer,
    TeamSerializer,
)
from games.tasks import build_game_report
from quizzes.views import PAGINATION

# ---------- host ----------


logger = logging.getLogger(__name__)


class GameListView(HostView):
    @extend_schema(parameters=PAGINATION, responses={200: GameSerializer(many=True)})
    def get(self, request: Request) -> Response:
        return self.paginated(request, services.list_games(self.host), GameSerializer)

    @extend_schema(request=GameCreateSerializer, responses={201: GameCreatedSerializer})
    def post(self, request: Request) -> Response:
        data = validated(GameCreateSerializer, request)
        game, screen_token = services.create_game(self.host, data["quiz_id"], data["venue_name"])
        game.screen_token = screen_token  # type: ignore[attr-defined]
        return Response(GameCreatedSerializer(game).data, status=status.HTTP_201_CREATED)


class GameDetailView(HostView):
    @extend_schema(responses={200: GameSerializer})
    def get(self, request: Request, game_id: int) -> Response:
        return Response(GameSerializer(services.get_owned_game(self.host, game_id)).data)


class ScreenTokenView(HostView):
    @extend_schema(request=None, responses={200: ScreenTokenSerializer})
    def post(self, request: Request, game_id: int) -> Response:
        token = services.rotate_screen_token(self.host, game_id)
        return Response({"screen_token": token})


class TeamListView(HostView):
    @extend_schema(responses={200: TeamSerializer(many=True)})
    def get(self, request: Request, game_id: int) -> Response:
        return Response(TeamSerializer(services.list_teams(self.host, game_id), many=True).data)


class GameReportView(HostView):
    """GET /games/{id}/report.csv: the results table of a finished game.

    Normally a Celery task has built it when the game ended; if not (no worker, broker
    down), it is built right here, so the download always works.
    """

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.STR})
    def get(self, request: Request, game_id: int) -> HttpResponse:
        game = services.get_owned_game(self.host, game_id)
        if game.status != GameStatus.FINISHED:
            raise conflict("game_not_finished", "The report is ready when the game is finished")
        report = GameReport.objects.filter(game=game, format=GameReport.Format.CSV).first()
        if report is None:
            build_game_report.apply(args=[game.id])  # synchronously, in this process
            report = GameReport.objects.get(game=game, format=GameReport.Format.CSV)
        response = HttpResponse(report.content, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="quiz-night-{game.code}.csv"'
        return response


# ---------- public (teams) ----------


class JoinView(APIView):
    def get_throttles(self) -> list[Any]:
        return [LookupThrottle() if self.request.method == "GET" else JoinThrottle()]

    @extend_schema(responses={200: GamePublicInfoSerializer})
    def get(self, request: Request, code: str) -> Response:
        game = services.get_active_game_by_code(code)
        return Response(
            {
                "code": game.code,
                "status": game.status,
                "venue_name": game.venue_name,
                "quiz_title": game.quiz.title,
            }
        )

    @extend_schema(request=TeamJoinSerializer, responses={201: TeamJoinResponseSerializer})
    def post(self, request: Request, code: str) -> Response:
        name = validated(TeamJoinSerializer, request)["name"]
        team, game, team_token = services.join_game(code, name)
        # The team row is committed; now tell the live game (host lobby, screen).
        hub = runtime_of(request).services.get("hub")
        if hub is not None:
            # Give this thread's pooled connection back first: the hub saves the change with
            # a connection of its own, and ten joins at once, each holding one while waiting,
            # would take the whole pool and wait for each other (found by Locust, D-49).
            db_connection.close()
            try:
                async_to_sync(hub.notify_team_joined)(game.id, team.id, team.name)
            except Exception:
                # The team is committed; the phone must get its token. The live game
                # picks the team up from Postgres when it connects (audit R-01).
                logger.warning(
                    "Team %s joined game %s, but the live game could not be told",
                    team.id,
                    game.id,
                    exc_info=True,
                )
        body = {
            "team_id": team.id,
            "game_id": game.id,
            "game_code": game.code,
            "name": team.name,
            "team_token": team_token,
        }
        return Response(body, status=status.HTTP_201_CREATED)
