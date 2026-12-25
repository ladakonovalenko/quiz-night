"""The leaderboard in raw SQL: a CTE and window functions (docs/SQL_GUIDE.md).

The app computes standings in Python (games.engine.scoring), because the live game keeps
its answers in memory or Redis. This is the same table straight from Postgres, a
teaching example for after a game (reports, statistics), and a test checks that both
agree to the row:

- the CTE `scores` adds up each team's points; a team without answers gets 0 (LEFT JOIN
  + COALESCE);
- RANK() gives equal scores the same place and skips the next ones: 1, 2, 2, 4;
- MAX(score) OVER () is the leader's score on every row, without a second query;
- ties are listed by name ignoring case, then by id, like the engine.
"""

from dataclasses import dataclass

from django.db import connection

LEADERBOARD = """
WITH scores AS (
    SELECT t.id AS team_id,
           t.name,
           COALESCE(SUM(a.points_awarded), 0) AS score
    FROM teams AS t
    LEFT JOIN answers AS a ON a.team_id = t.id AND a.game_id = t.game_id
    WHERE t.game_id = %s
    GROUP BY t.id, t.name
)
SELECT RANK() OVER (ORDER BY score DESC)        AS place,
       team_id,
       name,
       score,
       MAX(score) OVER () - score               AS behind_leader
FROM scores
ORDER BY score DESC, lower(name) COLLATE "C", team_id
"""


@dataclass(frozen=True)
class LeaderboardRow:
    place: int
    team_id: int
    name: str
    score: int
    behind_leader: int


def leaderboard_sql() -> str:
    return LEADERBOARD


def leaderboard(game_id: int) -> list[LeaderboardRow]:
    with connection.cursor() as cursor:
        cursor.execute(LEADERBOARD, [game_id])
        return [
            LeaderboardRow(
                place=int(place),
                team_id=int(team_id),
                name=str(name),
                score=int(score),  # SUM() is bigint/numeric in SQL
                behind_leader=int(behind),
            )
            for place, team_id, name, score, behind in cursor.fetchall()
        ]
