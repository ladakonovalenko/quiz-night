from datetime import datetime

from app.schemas.common import ApiModel, TeamName, VenueName


class GameCreate(ApiModel):
    quiz_id: int
    venue_name: VenueName = None


class GameOut(ApiModel):
    id: int
    quiz_id: int
    code: str
    status: str
    venue_name: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class GameCreated(GameOut):
    # Plain token, returned exactly once. Only its hash is stored.
    screen_token: str


class ScreenTokenOut(ApiModel):
    screen_token: str


class GamePublicInfo(ApiModel):
    """What anyone with the code may see before joining."""

    code: str
    status: str
    venue_name: str | None
    quiz_title: str


class TeamJoinRequest(ApiModel):
    name: TeamName


class TeamJoinResponse(ApiModel):
    team_id: int
    game_id: int
    game_code: str
    name: str
    # Plain token: the phone keeps it in localStorage to reconnect.
    team_token: str


class TeamOut(ApiModel):
    id: int
    name: str
    joined_at: datetime
