"""Builders for engine tests: a ready game state and a way to drive it to any phase."""

from games.engine import commands as c
from games.engine.clock import FakeClock
from games.engine.commands import Actor
from games.engine.engine import Result, apply
from games.engine.state import GameState, Phase, QuestionData, TeamState, new_game_state

HOST_ID = 1
OTHER_HOST_ID = 2
TEAM_A = 101
TEAM_B = 102
TEAM_C = 103

HOST = Actor.host(HOST_ID)
SYSTEM = Actor.system()

# Unique strings: easy to search for in JSON to prove they did NOT leak.
SECRET_ANSWER = "Секретна Відповідь Франко"
SECRET_VARIANT = "Таємний Варіант"


def question(qid: int, *, seconds: int = 30, points: int = 1, number: int = 1) -> QuestionData:
    return QuestionData(
        id=qid,
        round_number=1,
        round_title="Розминка",
        number_in_round=number,
        text=f"Питання {qid}?",
        correct_answer=SECRET_ANSWER if qid == 11 else f"Відповідь {qid}",
        accepted_variants=(SECRET_VARIANT,) if qid == 11 else (),
        answer_time_sec=seconds,
        points=points,
        explanation=f"Пояснення {qid}",
    )


def make_state(*, team_ids=(TEAM_A, TEAM_B), questions=None, threshold: int = 85) -> GameState:
    return new_game_state(
        game_id=7,
        code="K7MP4Q",
        host_id=HOST_ID,
        quiz_title="Тестовий квіз",
        similarity_threshold=threshold,
        questions=questions or [question(11, number=1), question(12, points=2, number=2)],
        teams=[TeamState(id=tid, name=f"Команда {tid}") for tid in team_ids],
    )


class Game:
    """A small driver: keeps state and a fake clock, applies commands as different actors."""

    def __init__(self, state: GameState | None = None) -> None:
        self.state = state or make_state()
        self.clock = FakeClock()
        self.last: Result | None = None

    def send(self, command: c.Command, actor: Actor = HOST) -> Result:
        self.last = apply(self.state, command, actor, self.clock.now())
        self.state = self.last.state
        return self.last

    def answer(self, team_id: int, text: str) -> Result:
        question = self.state.current_question
        assert question is not None
        return self.send(c.SubmitAnswer(question.id, text), Actor.team(team_id))

    def judge_all(self, is_correct: bool = True) -> None:
        for group in self.state.groups:
            self.send(c.Judge(is_correct=is_correct, group_id=group.id))

    def drive_to(self, phase: Phase) -> "Game":
        """Moves a fresh game to the given phase using only real commands."""
        steps = {
            Phase.LOBBY: [],
            Phase.QUESTION_ACTIVE: [c.StartGame()],
            Phase.QUESTION_CLOSED: [c.StartGame(), "answer", c.CloseQuestion()],
            Phase.REVIEW: [c.StartGame(), "answer", c.CloseQuestion(), c.OpenReview()],
            Phase.ANSWER_REVEALED: [
                c.StartGame(), "answer", c.CloseQuestion(), c.OpenReview(), "judge",
                c.RevealAnswer(),
            ],
            Phase.LEADERBOARD: [
                c.StartGame(), "answer", c.CloseQuestion(), c.OpenReview(), "judge",
                c.RevealAnswer(), c.ShowLeaderboard(),
            ],
            Phase.FINISHED: [c.Finish()],
        }  # fmt: skip
        for step in steps[phase]:
            if step == "answer":
                self.answer(TEAM_A, "Франко")
            elif step == "judge":
                self.judge_all(True)
            else:
                self.send(step)
        assert self.state.phase == phase
        return self
