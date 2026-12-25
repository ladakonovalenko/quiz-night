"""The key queries use indexes on realistic data (docs/SQL_GUIDE.md).

The test seeds a small copy of the benchmark (200 games, 20 teams each, 30 answers per
team = 120 000 answers), runs ANALYZE so the planner has statistics, and reads the real
plans from `manage.py explain_queries` — nothing is forced, so a lost or unusable index
shows up as a Seq Scan or an extra Sort.
"""

from collections.abc import Iterator

import pytest
from django.core.management import call_command

from common.management.commands.explain_queries import explain

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(scope="module")
def plans(
    django_db_setup: None, django_db_blocker: pytest.FixtureRequest
) -> Iterator[dict[str, str]]:
    with django_db_blocker.unblock():  # type: ignore[attr-defined]
        call_command("bench_seed", games=200, hosts=20, stdout=None)
        names = ["join", "join_count", "host_history", "game_answers", "game_teams",
                 "stale_games", "leaderboard_sql"]  # fmt: skip
        found = {name: explain(name)[1] for name in names}
        # games has a few hundred rows here: reading it whole is cheaper, so for its
        # queries check that an index CAN serve them (like ix_games_code's test).
        for name in ("join", "host_history"):
            found[f"{name}:indexed"] = explain(name, prefer_indexes=True)[1]
        yield found
        call_command("flush", interactive=False, verbosity=0)


def test_joining_finds_the_game_by_its_active_code(plans: dict[str, str]) -> None:
    assert "uq_games_active_code" in plans["join:indexed"], plans["join:indexed"]
    assert "Seq Scan on teams" not in plans["join_count"], plans["join_count"]


def test_the_hosts_game_list_is_read_in_order_from_an_index(plans: dict[str, str]) -> None:
    plan = plans["host_history:indexed"]
    assert "ix_games_host_created" in plan, plan
    assert "Sort" not in plan, plan  # the index already has the order: no sort step


def test_the_clean_up_does_not_read_every_answer(plans: dict[str, str]) -> None:
    """It used to join all answers of all games to find the last one of 20 open games."""
    plan = plans["stale_games"]
    assert "Seq Scan on answers" not in plan, plan
    assert "ix_answers_game_submitted" in plan, plan


def test_a_games_answers_and_teams_come_from_indexes(plans: dict[str, str]) -> None:
    for name in ("game_answers", "game_teams", "leaderboard_sql"):
        assert "Seq Scan on answers" not in plans[name], (name, plans[name])
        assert "Seq Scan on teams" not in plans[name], (name, plans[name])
