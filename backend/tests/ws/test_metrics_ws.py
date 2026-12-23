"""/metrics sees open sockets and answers of the WebSocket layer."""

from starlette.testclient import TestClient

from common.metrics import REGISTRY
from tests.ws.helpers import host_url, receive_until, send, setup_game, snapshot, team_url


def value(name: str, labels: dict[str, str]) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_sockets_and_answers_are_counted(tc: TestClient) -> None:
    s = setup_game(tc)
    accepted = value("quiz_answers_total", {"result": "accepted"})
    rejected = value("quiz_answers_total", {"result": "rejected"})
    handled = value("quiz_ws_command_seconds_count", {"type": "submit_answer"})

    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as cats,
        tc.websocket_connect(team_url(s, "Сови")) as owls,
    ):
        for ws in (host, cats, owls):
            snapshot(ws)
        assert value("quiz_ws_connections", {"role": "team"}) == 2
        assert value("quiz_ws_connections", {"role": "host"}) == 1
        assert value("quiz_rooms", {}) == 1

        send(host, "host:start_game")
        question = receive_until(cats, "question_started")["question"]
        receive_until(owls, "question_started")
        send(cats, "submit_answer", {"question_id": question["id"], "text": "Франко"})
        receive_until(cats, "answer_accepted")
        send(owls, "submit_answer", {"question_id": question["id"] + 999, "text": "x"})
        receive_until(owls, "answer_rejected")

    assert value("quiz_answers_total", {"result": "accepted"}) == accepted + 1
    assert value("quiz_answers_total", {"result": "rejected"}) == rejected + 1
    assert value("quiz_ws_command_seconds_count", {"type": "submit_answer"}) == handled + 2
