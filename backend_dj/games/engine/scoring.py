"""Points and leaderboard. Scores are always computed from answers, never stored separately."""

from collections.abc import Iterable

from games.engine.state import REVEALED_PHASES, AnswerState, GameState, Standing


def scores_from(teams: Iterable[int], answers: Iterable[AnswerState]) -> dict[int, int]:
    scores = dict.fromkeys(teams, 0)
    for answer in answers:
        if answer.team_id in scores:
            scores[answer.team_id] += answer.points_awarded
    return scores


def all_answers(state: GameState) -> list[AnswerState]:
    return [a for by_team in state.answers.values() for a in by_team.values()]


def team_scores(state: GameState) -> dict[int, int]:
    return scores_from(state.teams, all_answers(state))


def revealed_scores(state: GameState) -> dict[int, int]:
    """Scores counting only questions whose answer is already public.

    While the host is judging, a team must not see its score jump:
    that would reveal whether its answer was right before the reveal.
    """
    revealed_ids = {q.id for q in state.questions[: state.question_index]}
    if state.phase in REVEALED_PHASES:
        current = state.current_question
        if current is not None:
            revealed_ids.add(current.id)
    answers = [a for a in all_answers(state) if a.question_id in revealed_ids]
    return scores_from(state.teams, answers)


def build_standings(scores: dict[int, int], names: dict[int, str], previous: dict[int, int]):
    """Sorted by score; equal scores share a place (1, 1, 3); ties listed by name."""
    ordered = sorted(scores, key=lambda tid: (-scores[tid], names[tid].casefold(), tid))
    return tuple(
        Standing(
            team_id=team_id,
            name=names[team_id],
            score=scores[team_id],
            delta=scores[team_id] - previous.get(team_id, 0),
            # Place = 1 + number of teams with strictly more points.
            place=1 + sum(1 for other in scores.values() if other > scores[team_id]),
        )
        for team_id in ordered
    )


def leaderboard_now(state: GameState) -> tuple[Standing, ...]:
    names = {team.id: team.name for team in state.teams.values()}
    return build_standings(team_scores(state), names, state.last_shown_scores)
