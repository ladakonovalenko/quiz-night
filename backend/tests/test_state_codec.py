"""GameState survives a JSON round trip in every phase of a real game."""

import json

import pytest

from app.engine import commands as c
from app.engine.state import Phase
from app.realtime.state_codec import decode_state, encode_state
from tests.engine.helpers import TEAM_A, TEAM_B, Game


def game_in(phase: Phase) -> Game:
    game = Game()
    if phase == Phase.LOBBY:
        return game
    game.send(c.StartGame())
    game.answer(TEAM_A, "Франко")
    game.answer(TEAM_B, "І. Франко")
    # Commands that lead to the next phase; None = judge everything, then reveal.
    steps = [c.CloseQuestion(), c.OpenReview(), None, c.ShowLeaderboard(), c.Finish()]
    for command in steps:
        if game.state.phase == phase:
            break
        if command is None:
            game.judge_all(True)
            command = c.RevealAnswer()
        game.send(command)
    assert game.state.phase == phase
    return game


@pytest.mark.parametrize("phase", list(Phase))
def test_round_trip_is_lossless(phase: Phase) -> None:
    state = game_in(phase).state

    restored = decode_state(encode_state(state))

    # Dataclass equality compares every field, nested ones included.
    assert restored == state


def test_round_trip_after_a_second_question_started() -> None:
    game = game_in(Phase.LEADERBOARD)
    game.send(c.Next())  # q12 active, its answers dict is empty but present

    restored = decode_state(encode_state(game.state))

    assert restored == game.state
    assert list(restored.answers) == list(game.state.answers)  # order kept


def test_encoded_state_is_readable_json() -> None:
    raw = encode_state(game_in(Phase.REVIEW).state)
    data = json.loads(raw)

    assert data["phase"] == "review"
    assert "Франко" in raw  # ensure_ascii=False: Ukrainian stays readable in redis-cli
    assert data["groups"][0]["id"] == "g1"


def test_unknown_format_is_rejected() -> None:
    raw = json.loads(encode_state(game_in(Phase.LOBBY).state))
    raw["format"] = 999

    with pytest.raises(ValueError, match="Unsupported"):
        decode_state(json.dumps(raw))
