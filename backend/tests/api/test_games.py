"""Games: room codes, screen tokens, team joining."""

import asyncio

import pytest
from django.db import connection, transaction
from httpx import AsyncClient

from common import limits
from common.security import tokens_match
from games import services as game_service
from games.models import Answer, Game, GameStatus, Team
from tests.conftest import orm
from tests.factories import (
    add_question,
    add_round,
    create_game,
    create_quiz,
    create_ready_quiz,
    error_code,
    join,
)

# ---------- codes (pure functions) ----------


def test_generated_codes_use_only_safe_characters() -> None:
    for _ in range(500):
        code = game_service.generate_game_code()
        assert len(code) == limits.GAME_CODE_LENGTH
        assert set(code) <= set(limits.GAME_CODE_ALPHABET)
        assert not set(code) & set("0O1I")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("K7MP4Q", "K7MP4Q"),
        ("  k7mp4q ", "K7MP4Q"),
        ("K7MP4", None),  # too short
        ("K7MP4QQ", None),  # too long
        ("K7MP0Q", None),  # zero is never used in codes
        ("K7MPIQ", None),  # I is never used in codes
        ("K7-P4Q", None),
    ],
)
def test_normalize_game_code(raw: str, expected: str | None) -> None:
    assert game_service.normalize_game_code(raw) == expected


# ---------- creating games ----------


async def test_create_game(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_ready_quiz(client, host_headers)

    response = await client.post(
        "/games",
        json={"quiz_id": quiz["id"], "venue_name": "Кав'ярня «Львівська»"},
        headers=host_headers,
    )

    assert response.status_code == 201
    game = response.json()
    assert game["status"] == "lobby"
    assert game["venue_name"] == "Кав'ярня «Львівська»"
    assert game_service.normalize_game_code(game["code"]) == game["code"]
    # Only the hash is stored, and it matches the token we got once.
    stored = await orm(lambda: Game.objects.get(id=game["id"]).screen_token_hash)
    assert stored is not None
    assert stored != game["screen_token"]
    assert tokens_match(game["screen_token"], stored)


async def test_screen_token_is_not_returned_again(client: AsyncClient, host_headers: dict) -> None:
    game = await create_game(client, host_headers)

    fetched = (await client.get(f"/games/{game['id']}", headers=host_headers)).json()
    listed = (await client.get("/games", headers=host_headers)).json()

    assert "screen_token" not in fetched
    assert all("screen_token" not in g for g in listed)


async def test_cannot_start_game_with_empty_quiz(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    await add_round(client, host_headers, quiz["id"])  # a round, but no questions

    response = await client.post("/games", json={"quiz_id": quiz["id"]}, headers=host_headers)

    assert response.status_code == 409
    assert error_code(response) == "quiz_empty"


async def test_code_collision_retries_with_a_new_code(
    client: AsyncClient, host_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = await create_game(client, host_headers)
    codes = iter([first["code"], first["code"], "ZZZZ22"])
    monkeypatch.setattr(game_service, "generate_game_code", lambda: next(codes))

    second = await create_game(client, host_headers)

    assert second["code"] == "ZZZZ22"


async def test_code_generation_gives_up_after_too_many_collisions(
    client: AsyncClient, host_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = await create_game(client, host_headers)
    monkeypatch.setattr(game_service, "generate_game_code", lambda: first["code"])

    response = await client.post("/games", json={"quiz_id": first["quiz_id"]}, headers=host_headers)

    assert response.status_code == 503
    assert error_code(response) == "code_generation_failed"


async def test_code_can_be_reused_after_game_finished(
    client: AsyncClient, host_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = await create_game(client, host_headers)
    await orm(lambda: Game.objects.filter(id=first["id"]).update(status=GameStatus.FINISHED))
    monkeypatch.setattr(game_service, "generate_game_code", lambda: first["code"])

    second = await create_game(client, host_headers, first["quiz_id"])

    assert second["code"] == first["code"]
    assert second["id"] != first["id"]


async def test_rotate_screen_token(client: AsyncClient, host_headers: dict) -> None:
    game = await create_game(client, host_headers)

    response = await client.post(f"/games/{game['id']}/screen-token", headers=host_headers)

    assert response.status_code == 200
    new_token = response.json()["screen_token"]
    stored = await orm(lambda: Game.objects.get(id=game["id"]).screen_token_hash)
    assert stored is not None
    assert tokens_match(new_token, stored)
    assert not tokens_match(game["screen_token"], stored)  # the old link is dead


async def test_quiz_with_games_cannot_be_deleted(client: AsyncClient, host_headers: dict) -> None:
    game = await create_game(client, host_headers)

    response = await client.delete(f"/quizzes/{game['quiz_id']}", headers=host_headers)

    assert response.status_code == 409
    assert error_code(response) == "quiz_has_games"


async def test_answered_question_and_its_round_cannot_be_deleted(
    client: AsyncClient, host_headers: dict
) -> None:
    quiz = await create_quiz(client, host_headers)
    round_ = await add_round(client, host_headers, quiz["id"])
    question = await add_question(client, host_headers, round_["id"])
    game = await create_game(client, host_headers, quiz["id"])
    team = (await join(client, game["code"], "Котики")).json()
    # Answers are written by the WebSocket layer (stage 4); here we insert one directly.
    await orm(
        lambda: Answer.objects.create(
            game_id=game["id"],
            question_id=question["id"],
            team_id=team["team_id"],
            raw_text="Франко",
            normalized_text="франко",
        )
    )

    question_response = await client.delete(f"/questions/{question['id']}", headers=host_headers)
    round_response = await client.delete(f"/rounds/{round_['id']}", headers=host_headers)

    assert question_response.status_code == 409
    assert error_code(question_response) == "question_has_answers"
    assert round_response.status_code == 409
    assert error_code(round_response) == "round_has_answers"


# ---------- joining (public, no host token) ----------


async def test_public_game_info(client: AsyncClient, host_headers: dict) -> None:
    game = await create_game(client, host_headers)

    response = await client.get(f"/join/{game['code'].lower()}")

    assert response.status_code == 200
    assert response.json() == {
        "code": game["code"],
        "status": "lobby",
        "venue_name": None,
        "quiz_title": "Ерудит-вечір",
    }


async def test_unknown_or_finished_game_is_not_found(
    client: AsyncClient, host_headers: dict
) -> None:
    game = await create_game(client, host_headers)
    await orm(lambda: Game.objects.filter(id=game["id"]).update(status=GameStatus.FINISHED))

    finished = await client.get(f"/join/{game['code']}")
    unknown = await client.get("/join/ZZZZZZ")
    malformed = await client.get("/join/not-a-code")
    join_finished = await join(client, game["code"], "Запізнилися")

    for response in [finished, unknown, malformed, join_finished]:
        assert response.status_code == 404
        assert error_code(response) == "game_not_found"


async def test_join_game(client: AsyncClient, host_headers: dict) -> None:
    game = await create_game(client, host_headers)

    response = await join(client, f" {game['code'].lower()} ", "  Нічні   сови ")

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Нічні сови"
    assert body["game_code"] == game["code"]
    stored = await orm(lambda: Team.objects.get(id=body["team_id"]).token_hash)
    assert stored is not None
    assert tokens_match(body["team_token"], stored)


async def test_team_names_are_unique_case_insensitive(
    client: AsyncClient, host_headers: dict
) -> None:
    game = await create_game(client, host_headers)
    await join(client, game["code"], "Котики")

    response = await join(client, game["code"], "КОТИКИ")

    assert response.status_code == 409
    assert error_code(response) == "team_name_taken"


async def test_same_team_name_is_fine_in_another_game(
    client: AsyncClient, host_headers: dict
) -> None:
    game_a = await create_game(client, host_headers)
    game_b = await create_game(client, host_headers, game_a["quiz_id"])

    first = await join(client, game_a["code"], "Котики")
    second = await join(client, game_b["code"], "Котики")

    assert first.status_code == second.status_code == 201


async def test_team_name_validation(client: AsyncClient, host_headers: dict) -> None:
    game = await create_game(client, host_headers)

    empty = await join(client, game["code"], "   ")
    too_long = await join(client, game["code"], "я" * 41)
    exactly_40 = await join(client, game["code"], "я" * 40)

    assert empty.status_code == 422
    assert too_long.status_code == 422
    assert exactly_40.status_code == 201


async def test_game_accepts_at_most_50_teams(client: AsyncClient, host_headers: dict) -> None:
    game = await create_game(client, host_headers)
    for number in range(limits.MAX_TEAMS_PER_GAME):
        response = await join(client, game["code"], f"Команда {number}")
        assert response.status_code == 201

    response = await join(client, game["code"], "Зайва команда")

    assert response.status_code == 409
    assert error_code(response) == "game_full"


async def test_simultaneous_joins_with_same_name(client: AsyncClient, host_headers: dict) -> None:
    game = await create_game(client, host_headers)

    # Two phones press "Join" at the same moment with the same name.
    responses = await asyncio.gather(*(join(client, game["code"], "Близнюки") for _ in range(5)))

    statuses = sorted(r.status_code for r in responses)
    assert statuses == [201, 409, 409, 409, 409]


async def test_host_sees_teams_in_join_order(client: AsyncClient, host_headers: dict) -> None:
    game = await create_game(client, host_headers)
    for name in ["Перші", "Другі", "Треті"]:
        await join(client, game["code"], name)

    response = await client.get(f"/games/{game['id']}/teams", headers=host_headers)

    assert response.status_code == 200
    assert [t["name"] for t in response.json()] == ["Перші", "Другі", "Треті"]


# ---------- team names that look the same or hide something (hardening) ----------


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Team", "Теаm"),  # Cyrillic Т, е, а
        ("Котики", "Kотики"),  # Latin K
        ("Сови", "COBИ"),  # Latin C, O, B in upper case
        ("Нічні сови", "  нічні   СОВИ "),  # spaces and case
    ],
)
async def test_look_alike_team_names_are_one_name(
    client: AsyncClient, host_headers: dict, first: str, second: str
) -> None:
    game = await create_game(client, host_headers)
    assert (await join(client, game["code"], first)).status_code == 201

    response = await join(client, game["code"], second)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "team_name_taken"


async def test_different_emoji_names_are_different_teams(
    client: AsyncClient, host_headers: dict
) -> None:
    game = await create_game(client, host_headers)
    family = "👨\u200d👩\u200d👧"  # one picture glued by zero-width joiners: allowed
    for name in ["🐱🐱", "🎉🎉", "Котики!", "Котики", f"{family} Родина"]:
        assert (await join(client, game["code"], name)).status_code == 201, name


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("\u200b", "zero-width space: an invisible team"),
        ("Котики\u200b", "zero-width space inside: a second «Котики»"),
        ("\u202eикитоК", "right-to-left override: the text is shown turned around"),
        ("\u200d", "a lone emoji joiner: nothing visible"),
        ("\u0301\u0301", "accents with no letter: nothing visible"),
    ],
)
async def test_invisible_or_tricky_names_are_rejected(
    client: AsyncClient, host_headers: dict, name: str, why: str
) -> None:
    game = await create_game(client, host_headers)
    response = await join(client, game["code"], name)
    assert response.status_code == 422, why


@pytest.mark.django_db
def test_game_lookup_by_code_can_use_an_index() -> None:
    """Every WebSocket connection finds its game by code, finished games included.
    Without ix_games_code this was a sequential scan of all games ever played."""
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET LOCAL enable_seqscan = off")  # tiny table: force the choice
        cursor.execute("EXPLAIN SELECT id FROM games WHERE code = 'ABC234'")
        plan = [row[0] for row in cursor.fetchall()]
    assert any("ix_games_code" in line for line in plan), plan


# ---------- report (Celery stage) ----------


async def test_report_needs_a_finished_game_and_its_owner(
    client: AsyncClient, host_headers: dict, other_host_headers: dict
) -> None:
    game = await create_game(client, host_headers)
    url = f"/games/{game['id']}/report.csv"

    early = await client.get(url, headers=host_headers)
    stranger = await client.get(url, headers=other_host_headers)

    assert early.status_code == 409 and error_code(early) == "game_not_finished"
    assert stranger.status_code == 404


async def test_report_is_built_on_demand_when_the_task_did_not_run(
    client: AsyncClient, host_headers: dict
) -> None:
    game = await create_game(client, host_headers)
    await join(client, game["code"], "Котики")
    await orm(lambda: Game.objects.filter(id=game["id"]).update(status=GameStatus.FINISHED))

    response = await client.get(f"/games/{game['id']}/report.csv", headers=host_headers)

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert f"quiz-night-{game['code']}.csv" in response.headers["content-disposition"]
    assert "Котики" in response.text


async def test_join_gives_its_db_connection_back_before_waiting_for_the_hub(
    client: AsyncClient, host_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a pool, a join that holds its connection while the hub needs one deadlocks."""
    from games import views

    seen: list[bool] = []

    def fake_async_to_sync(fn: object) -> object:
        def call(*_args: object) -> None:
            seen.append(views.db_connection.connection is None)  # in the view's thread

        return call

    monkeypatch.setattr(views, "async_to_sync", fake_async_to_sync)
    game = await create_game(client, host_headers)
    await join(client, game["code"], "Котики")
    assert seen == [True]
