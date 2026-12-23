"""Review (groups and judging), reveal, points, leaderboard, finish, late teams."""

import json

import pytest

from games.engine import commands as c
from games.engine.errors import EngineError, ErrorCode
from games.engine.scoring import build_standings
from games.engine.state import Phase
from tests.engine.helpers import SYSTEM, TEAM_A, TEAM_B, TEAM_C, Game, make_state


def closed_with(answers: dict[int, str]) -> Game:
    game = Game(make_state(team_ids=(TEAM_A, TEAM_B, TEAM_C)))
    game.send(c.StartGame())
    for team_id, text in answers.items():
        game.answer(team_id, text)
    game.send(c.CloseQuestion())
    return game


# ---------- review ----------


def test_open_review_groups_answers_and_tells_only_the_host() -> None:
    game = closed_with({TEAM_A: "Франко", TEAM_B: "франко!", TEAM_C: "Шевченко"})

    result = game.send(c.OpenReview())

    assert game.state.phase == Phase.REVIEW
    assert [len(g.team_ids) for g in game.state.groups] == [2, 1]
    (message,) = result.messages
    assert message.type == "review_ready"
    assert {r.value for r in message.audience.roles} == {"host"}
    assert message.payload["groups"][0]["verdict"] == "pending"


def test_judge_a_whole_group() -> None:
    game = closed_with({TEAM_A: "Франко", TEAM_B: "франко", TEAM_C: "Шевченко"})
    game.send(c.OpenReview())
    franko = game.state.groups[0]

    result = game.send(c.Judge(is_correct=True, group_id=franko.id))

    answers = game.state.answers[11]
    assert answers[TEAM_A].is_correct is True
    assert answers[TEAM_B].is_correct is True
    assert answers[TEAM_A].points_awarded == 1
    assert answers[TEAM_C].is_correct is None
    assert result.messages[0].payload["groups"][0]["verdict"] == "correct"


def test_judge_single_teams_inside_a_group() -> None:
    game = closed_with({TEAM_A: "Франко", TEAM_B: "франко"})
    game.send(c.OpenReview())

    game.send(c.Judge(is_correct=True, team_ids=(TEAM_A,)))
    game.send(c.Judge(is_correct=False, team_ids=(TEAM_B,)))

    payload = game.last.messages[0].payload
    assert payload["groups"][0]["verdict"] == "mixed"


def test_judging_again_overrides_the_verdict() -> None:
    game = closed_with({TEAM_A: "Франко"})
    game.send(c.OpenReview())

    game.send(c.Judge(is_correct=True, team_ids=(TEAM_A,)))
    game.send(c.Judge(is_correct=False, team_ids=(TEAM_A,)))

    assert game.state.answers[11][TEAM_A].is_correct is False
    assert game.state.answers[11][TEAM_A].points_awarded == 0


# ---------- review deltas (N-02) ----------


def test_a_verdict_sends_only_the_group_it_touched() -> None:
    game = closed_with({TEAM_A: "Франко", TEAM_B: "франко", TEAM_C: "Шевченко"})
    game.send(c.OpenReview())
    franko, shevchenko = game.state.groups

    result = game.send(c.Judge(is_correct=True, group_id=franko.id))

    (message,) = result.messages
    assert message.type == "review_groups_updated"
    assert {r.value for r in message.audience.roles} == {"host"}
    assert message.payload["question_id"] == 11
    assert [g["id"] for g in message.payload["groups"]] == [franko.id]
    assert message.payload["groups"][0]["verdict"] == "correct"
    assert shevchenko.id not in {g["id"] for g in message.payload["groups"]}


def test_a_verdict_on_teams_from_two_groups_sends_both() -> None:
    game = closed_with({TEAM_A: "Франко", TEAM_B: "Шевченко", TEAM_C: "Леся"})
    game.send(c.OpenReview())
    ids = {tid: g.id for g in game.state.groups for tid in g.team_ids}

    result = game.send(c.Judge(is_correct=False, team_ids=(TEAM_A, TEAM_B)))

    sent = [g["id"] for g in result.messages[0].payload["groups"]]
    assert sorted(sent) == sorted([ids[TEAM_A], ids[TEAM_B]])
    assert ids[TEAM_C] not in sent


def test_the_delta_is_smaller_than_the_full_review() -> None:
    teams = {TEAM_A: "Франко", TEAM_B: "Шевченко", TEAM_C: "Леся Українка"}
    game = closed_with(teams)
    full = game.send(c.OpenReview()).messages[0].payload
    first = game.state.groups[0]

    delta = game.send(c.Judge(is_correct=True, group_id=first.id)).messages[0].payload

    assert len(json.dumps(delta)) < len(json.dumps(full))


@pytest.mark.parametrize(
    ("judge", "code"),
    [
        (c.Judge(is_correct=True), ErrorCode.INVALID_PAYLOAD),
        (c.Judge(is_correct=True, group_id="g1", team_ids=(TEAM_A,)), ErrorCode.INVALID_PAYLOAD),
        (c.Judge(is_correct=True, team_ids=()), ErrorCode.INVALID_PAYLOAD),
        (c.Judge(is_correct=True, group_id="g99"), ErrorCode.UNKNOWN_GROUP),
        (c.Judge(is_correct=True, team_ids=(TEAM_C,)), ErrorCode.UNKNOWN_ANSWER),
    ],
    ids=["nothing", "both", "empty-list", "unknown-group", "team-without-answer"],
)
def test_invalid_judge_commands(judge: c.Judge, code: ErrorCode) -> None:
    game = closed_with({TEAM_A: "Франко"})
    game.send(c.OpenReview())

    with pytest.raises(EngineError) as error:
        game.send(judge)

    assert error.value.code == code
    assert game.state.answers[11][TEAM_A].is_correct is None


def test_cannot_reveal_while_answers_are_unjudged() -> None:
    game = closed_with({TEAM_A: "Франко", TEAM_B: "Шевченко"})
    game.send(c.OpenReview())
    game.send(c.Judge(is_correct=True, team_ids=(TEAM_A,)))

    with pytest.raises(EngineError) as error:
        game.send(c.RevealAnswer())

    assert error.value.code == ErrorCode.UNJUDGED_ANSWERS
    assert "1 answer" in error.value.message


def test_question_without_answers_can_be_revealed() -> None:
    game = closed_with({})
    game.send(c.OpenReview())

    game.send(c.RevealAnswer())

    assert game.state.groups == ()
    assert game.state.phase == Phase.ANSWER_REVEALED


def test_verdicts_are_frozen_after_reveal() -> None:
    game = closed_with({TEAM_A: "Франко"})
    game.send(c.OpenReview())
    game.judge_all(True)
    game.send(c.RevealAnswer())

    with pytest.raises(EngineError) as error:
        game.send(c.Judge(is_correct=False, team_ids=(TEAM_A,)))

    assert error.value.code == ErrorCode.INVALID_TRANSITION


# ---------- reveal ----------


def test_reveal_tells_each_team_its_own_result() -> None:
    game = closed_with({TEAM_A: "Франко", TEAM_B: "Шевченко"})
    game.send(c.OpenReview())
    game.send(c.Judge(is_correct=True, team_ids=(TEAM_A,)))
    game.send(c.Judge(is_correct=False, team_ids=(TEAM_B,)))

    result = game.send(c.RevealAnswer())

    public = result.messages[0]
    assert public.audience.team_id is None
    assert public.payload["correct_count"] == 1
    assert public.payload["answered_count"] == 2
    per_team = {m.audience.team_id: m.payload for m in result.messages[1:]}
    assert per_team[TEAM_A]["your_answer"] == {
        "text": "Франко",
        "is_correct": True,
        "points_awarded": 1,
    }
    assert per_team[TEAM_A]["your_score"] == 1
    assert per_team[TEAM_B]["your_answer"]["is_correct"] is False
    assert per_team[TEAM_C]["your_answer"] is None  # did not answer
    assert per_team[TEAM_C]["your_score"] == 0


def test_points_follow_the_question_value() -> None:
    game = Game().drive_to(Phase.ANSWER_REVEALED)  # q11: team A correct, 1 point
    game.send(c.Next())  # q12 is worth 2 points
    game.answer(TEAM_A, "Відповідь 12")
    game.send(c.CloseQuestion())
    game.send(c.OpenReview())
    game.judge_all(True)
    game.send(c.RevealAnswer())

    assert game.state.answers[12][TEAM_A].points_awarded == 2


# ---------- leaderboard ----------


def test_standings_share_places_on_equal_scores() -> None:
    names = {1: "Альфа", 2: "Бета", 3: "Гамма", 4: "Дельта"}
    scores = {1: 5, 2: 7, 3: 5, 4: 2}

    standings = build_standings(scores, names, previous={})

    assert [(s.name, s.score, s.place) for s in standings] == [
        ("Бета", 7, 1),
        ("Альфа", 5, 2),
        ("Гамма", 5, 2),
        ("Дельта", 2, 4),  # 1, 2, 2, 4 — not 1, 2, 2, 3
    ]


def test_all_zero_scores_share_first_place() -> None:
    standings = build_standings({1: 0, 2: 0}, {1: "Б", 2: "А"}, previous={})

    assert [(s.name, s.place) for s in standings] == [("А", 1), ("Б", 1)]


def test_delta_is_relative_to_the_previously_shown_leaderboard() -> None:
    game = Game().drive_to(Phase.LEADERBOARD)  # after q11: A=1, B=0
    first = {s.name: (s.score, s.delta) for s in game.state.leaderboard}
    assert first == {"Команда 101": (1, 1), "Команда 102": (0, 0)}

    game.send(c.Next())
    game.answer(TEAM_A, "Відповідь 12")
    game.answer(TEAM_B, "Відповідь 12")
    game.send(c.CloseQuestion())
    game.send(c.OpenReview())
    game.judge_all(True)  # q12 is worth 2
    game.send(c.RevealAnswer())
    result = game.send(c.ShowLeaderboard())

    teams = {t["name"]: t for t in result.messages[0].payload["teams"]}
    assert (teams["Команда 101"]["score"], teams["Команда 101"]["delta"]) == (3, 2)
    assert (teams["Команда 102"]["score"], teams["Команда 102"]["delta"]) == (2, 2)
    assert teams["Команда 101"]["place"] == 1


# ---------- next / finish ----------


def test_next_after_last_question_finishes_the_game() -> None:
    game = Game().drive_to(Phase.ANSWER_REVEALED)
    game.send(c.Next())  # q12
    game.send(c.CloseQuestion())
    game.send(c.OpenReview())
    game.send(c.RevealAnswer())

    result = game.send(c.Next())

    assert game.state.phase == Phase.FINISHED
    assert result.messages[0].type == "game_finished"
    final = result.messages[0].payload["leaderboard"]
    assert [t["name"] for t in final] == ["Команда 101", "Команда 102"]


def test_host_can_cancel_a_game_in_the_lobby() -> None:
    game = Game()

    game.send(c.Finish())

    assert game.state.phase == Phase.FINISHED


def test_game_cannot_start_without_teams() -> None:
    game = Game(make_state(team_ids=()))

    with pytest.raises(EngineError) as error:
        game.send(c.StartGame())

    assert error.value.code == ErrorCode.NO_TEAMS


# ---------- teams joining ----------


def test_team_joining_in_the_lobby() -> None:
    game = Game(make_state(team_ids=()))

    result = game.send(c.TeamJoined(TEAM_A, "Котики"), SYSTEM)

    assert list(game.state.teams) == [TEAM_A]
    assert result.messages[0].payload == {"team": {"id": TEAM_A, "name": "Котики"}, "team_count": 1}


def test_team_joining_mid_question_updates_the_counter() -> None:
    game = Game().drive_to(Phase.QUESTION_ACTIVE)

    result = game.send(c.TeamJoined(TEAM_C, "Запізнілі"), SYSTEM)

    assert [m.type for m in result.messages] == ["team_joined", "answers_count"]
    assert result.messages[1].payload == {"submitted": 0, "total": 3}
    game.answer(TEAM_C, "Встигли")  # and can still answer the current question
    assert TEAM_C in game.state.answers[11]


def test_late_team_starts_with_zero_and_appears_on_the_leaderboard() -> None:
    game = Game().drive_to(Phase.ANSWER_REVEALED)
    game.send(c.TeamJoined(TEAM_C, "Запізнілі"), SYSTEM)

    game.send(c.ShowLeaderboard())

    scores = {s.team_id: s.score for s in game.state.leaderboard}
    assert scores[TEAM_C] == 0


def test_same_team_joining_twice_changes_nothing() -> None:
    game = Game()
    version = game.state.version

    result = game.send(c.TeamJoined(TEAM_A, "Інша назва"), SYSTEM)

    assert result.messages == ()
    assert game.state.teams[TEAM_A].name == "Команда 101"
    assert game.state.version == version


# ---------- engine guarantees ----------


def test_version_grows_with_every_change() -> None:
    game = Game()
    versions = [game.state.version]
    for command in [c.StartGame(), c.CloseQuestion(), c.OpenReview(), c.RevealAnswer()]:
        game.send(command)
        versions.append(game.state.version)

    assert versions == [0, 1, 2, 3, 4]


def test_successful_command_does_not_modify_the_input_state() -> None:
    game = Game()
    original = game.state

    game.send(c.StartGame())

    assert original.phase == Phase.LOBBY
    assert game.state is not original
