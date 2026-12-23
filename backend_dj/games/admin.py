from django.contrib import admin

from games.models import Answer, Game, GameReport, Team


class TeamInline(admin.TabularInline):
    model = Team
    fields = ("name", "joined_at")
    readonly_fields = fields
    extra = 0
    can_delete = False


@admin.register(Game)
class GameAdmin(admin.ModelAdmin):
    """Read-mostly view for superusers: games are run from the host page, not from here."""

    list_display = ("code", "quiz", "host", "status", "phase", "created_at")
    list_filter = ("status", "phase")
    search_fields = ("code", "quiz__title", "host__email")
    exclude = ("screen_token_hash",)
    readonly_fields = (
        "state_version",
        "quiz_snapshot",
        "groups",
        "leaderboard",
        "last_shown_scores",
    )
    inlines = [TeamInline]


@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    list_display = ("raw_text", "team", "question", "is_correct", "points_awarded")
    list_filter = ("is_correct",)
    search_fields = ("raw_text", "team__name")


@admin.register(GameReport)
class GameReportAdmin(admin.ModelAdmin):
    list_display = ("game", "format", "created_at")
    readonly_fields = ("game", "format", "content", "created_at")
