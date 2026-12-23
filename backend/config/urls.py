from django.conf import settings
from django.contrib import admin
from django.urls import path, re_path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from accounts.views import (
    LoginView,
    LogoutView,
    MeView,
    RefreshView,
    RegisterView,
    WsTicketView,
)
from common.admin_security import limited_admin_login
from common.spa import spa
from common.views import HealthView, MetricsView, ReadyView
from games.views import (
    GameDetailView,
    GameListView,
    GameReportView,
    JoinView,
    ScreenTokenView,
    TeamListView,
)
from quizzes.views import (
    QuestionCreateView,
    QuestionDetailView,
    QuestionOrderView,
    QuizDetailView,
    QuizListView,
    RoundCreateView,
    RoundDetailView,
    RoundOrderView,
)

# The same paths as the FastAPI version (no trailing slashes), so the frontend is unchanged.
urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("ready", ReadyView.as_view(), name="ready"),
    path("metrics", MetricsView.as_view(), name="metrics"),
    # auth
    path("auth/register", RegisterView.as_view(), name="register"),
    path("auth/login", LoginView.as_view(), name="login"),
    path("auth/me", MeView.as_view(), name="me"),
    path("auth/refresh", RefreshView.as_view(), name="refresh"),
    path("auth/logout", LogoutView.as_view(), name="logout"),
    path("auth/ws-ticket", WsTicketView.as_view(), name="ws-ticket"),
    # quiz editor
    path("quizzes", QuizListView.as_view(), name="quizzes"),
    path("quizzes/<str:quiz_id>", QuizDetailView.as_view(), name="quiz"),
    path("quizzes/<str:quiz_id>/rounds", RoundCreateView.as_view(), name="rounds"),
    path("quizzes/<str:quiz_id>/rounds/order", RoundOrderView.as_view(), name="round-order"),
    path("rounds/<str:round_id>", RoundDetailView.as_view(), name="round"),
    path("rounds/<str:round_id>/questions", QuestionCreateView.as_view(), name="questions"),
    path(
        "rounds/<str:round_id>/questions/order",
        QuestionOrderView.as_view(),
        name="question-order",
    ),
    path("questions/<str:question_id>", QuestionDetailView.as_view(), name="question"),
    # games
    path("games", GameListView.as_view(), name="games"),
    path("games/<str:game_id>", GameDetailView.as_view(), name="game"),
    path("games/<str:game_id>/screen-token", ScreenTokenView.as_view(), name="screen-token"),
    path("games/<str:game_id>/teams", TeamListView.as_view(), name="teams"),
    path("games/<str:game_id>/report.csv", GameReportView.as_view(), name="report"),
    path("join/<str:code>", JoinView.as_view(), name="join"),
    # admin (path from ADMIN_URL; its sign-in shares the /auth/login limit) and API docs
    path(f"{settings.APP.admin_url}login/", limited_admin_login, name="admin-login"),
    path(settings.APP.admin_url, admin.site.urls),
    path("api/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger"),
    # Where the FastAPI version had its docs (audit P-08).
    path("docs", RedirectView.as_view(url="/api/docs", permanent=True)),
    path("redoc", RedirectView.as_view(url="/api/docs", permanent=True)),
    path("openapi.json", RedirectView.as_view(url="/api/schema", permanent=True)),
    # Last: everything else is the built app (FRONTEND_DIST), or a JSON 404 without it.
    re_path(r"^(?P<path>.*)$", spa, name="spa"),
]

handler404 = "common.errors.json_404"
handler500 = "common.errors.json_500"
