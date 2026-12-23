"""The results table of a finished game, as CSV.

One row per team in leaderboard order: place, team, score, then for every question the
team's answer and the points it got. UTF-8 with a BOM, so Excel shows Cyrillic correctly.
"""

import csv
import io

from games.engine.scoring import leaderboard_now
from games.models import Game
from quizzes.models import Question
from realtime.state_loader import build_state


def game_csv(game: Game) -> str:
    if not Question.objects.filter(round__quiz_id=game.quiz_id).exists():
        # A game can't start without questions, but the quiz may have been emptied
        # afterwards; the report then lists just the teams.
        return _teams_only_csv(game)
    state = build_state(game)
    questions = state.questions
    out = io.StringIO()
    out.write("\ufeff")
    writer = csv.writer(out)
    header = ["place", "team", "score"]
    for number in range(1, len(questions) + 1):
        header += [f"Q{number} answer", f"Q{number} points"]
    writer.writerow(header)
    for standing in leaderboard_now(state):
        row: list[str | int] = [standing.place, standing.name, standing.score]
        for question in questions:
            answer = state.answers.get(question.id, {}).get(standing.team_id)
            row += [answer.raw_text, answer.points_awarded] if answer else ["", 0]
        writer.writerow(row)
    writer.writerow([])
    writer.writerow(["quiz", state.quiz_title])
    writer.writerow(["game", game.code])
    for number, question in enumerate(questions, start=1):
        writer.writerow([f"Q{number}", question.text, question.correct_answer])
    return out.getvalue()


def _teams_only_csv(game: Game) -> str:
    out = io.StringIO()
    out.write("\ufeff")
    writer = csv.writer(out)
    writer.writerow(["place", "team", "score"])
    for team in game.teams.order_by("joined_at", "id"):
        writer.writerow(["", team.name, 0])
    writer.writerow([])
    writer.writerow(["quiz", game.quiz.title])
    writer.writerow(["game", game.code])
    return out.getvalue()
