from rest_framework import serializers

from common import limits
from common.fields import Strict, StrictInt, StrictText, VisibleName
from games.models import Game, GameStatus, Team


class GameCreateSerializer(Strict):
    quiz_id = StrictInt()
    venue_name = StrictText(max_length=120, optional=True, required=False, default=None)


class GameSerializer(serializers.ModelSerializer[Game]):
    quiz_id = serializers.IntegerField()

    class Meta:
        model = Game
        fields = [
            "id",
            "quiz_id",
            "code",
            "status",
            "venue_name",
            "created_at",
            "started_at",
            "finished_at",
        ]
        read_only_fields = fields


class GameCreatedSerializer(GameSerializer):
    # Plain token, returned exactly once. Only its hash is stored.
    screen_token = serializers.CharField()

    class Meta(GameSerializer.Meta):
        fields = [*GameSerializer.Meta.fields, "screen_token"]
        read_only_fields = fields


class ScreenTokenSerializer(serializers.Serializer):
    screen_token = serializers.CharField()


class GamePublicInfoSerializer(serializers.Serializer):
    code = serializers.CharField()
    status = serializers.ChoiceField(choices=GameStatus.choices)
    venue_name = serializers.CharField(allow_null=True)
    quiz_title = serializers.CharField()


class TeamJoinSerializer(Strict):
    name = VisibleName(max_length=limits.TEAM_NAME_MAX_LENGTH)


class TeamJoinResponseSerializer(serializers.Serializer):
    team_id = serializers.IntegerField()
    game_id = serializers.IntegerField()
    game_code = serializers.CharField()
    name = serializers.CharField()
    # Plain token: the phone keeps it in localStorage to reconnect.
    team_token = serializers.CharField()


class TeamSerializer(serializers.ModelSerializer[Team]):
    class Meta:
        model = Team
        fields = ["id", "name", "joined_at"]
        read_only_fields = fields
