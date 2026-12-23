"""A socket that fails while connecting leaves the game's group (audit C-01).

The consumer joins the game's channel-layer group before the snapshot (so it misses no
event). If the hub then fails, e.g. the client left while its snapshot was being sent
(a phone losing signal, React StrictMode mounting twice), the socket stayed in the group:
with the Redis layer every later event of the game was still queued for a dead channel.
"""

import pytest
from channels.layers import channel_layers
from channels.testing import WebsocketCommunicator

from common.app_settings import AppSettings
from realtime.app import QuizApp, create_app
from tests.ws.test_channels_communicator import make_game

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def app(settings_obj: AppSettings) -> QuizApp:
    return create_app(settings_obj)


def members(app: QuizApp) -> int:
    layer = channel_layers[app.runtime.services["layer_alias"]]
    return sum(len(channels) for channels in layer.groups.values())  # type: ignore[attr-defined]


async def test_a_failed_connect_leaves_the_group(app: QuizApp, monkeypatch) -> None:
    game, _host_token, teams = await make_game(app)
    hub = app.runtime.services["hub"]

    async def client_left(connection: object) -> None:
        raise RuntimeError("the client left while its snapshot was sent")

    monkeypatch.setattr(hub, "connect", client_left)
    ws = WebsocketCommunicator(app, f"/ws/games/{game['code']}?team_token={teams['A']}")
    with pytest.raises(RuntimeError):
        await ws.connect()
        await ws.receive_output(timeout=1)
    assert members(app) == 0


async def test_normal_sockets_leave_the_group_on_disconnect(app: QuizApp) -> None:
    game, _host_token, teams = await make_game(app)
    ws = WebsocketCommunicator(app, f"/ws/games/{game['code']}?team_token={teams['A']}")
    connected, _ = await ws.connect()
    assert connected
    await ws.receive_json_from(timeout=3)  # snapshot
    assert members(app) == 1
    await ws.disconnect()
    assert members(app) == 0
