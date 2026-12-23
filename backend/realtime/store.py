"""Where live game states are kept between messages.

GameStateStore is an interface (Protocol): the hub only calls get/save/delete.
InMemoryStateStore keeps states in a dict - enough for one server process.
RedisStateStore (stage 6) will keep them in Redis, so several processes
can share games and a restart does not lose them.
"""

from typing import Protocol

from games.engine.state import GameState


class GameStateStore(Protocol):
    async def get(self, game_id: int) -> GameState | None: ...

    async def save(self, state: GameState) -> None: ...

    async def delete(self, game_id: int) -> None: ...


class InMemoryStateStore:
    def __init__(self) -> None:
        self._states: dict[int, GameState] = {}

    async def get(self, game_id: int) -> GameState | None:
        # The engine never mutates a state it was given, so sharing the object is safe.
        return self._states.get(game_id)

    async def save(self, state: GameState) -> None:
        self._states[state.game_id] = state

    async def delete(self, game_id: int) -> None:
        self._states.pop(game_id, None)
