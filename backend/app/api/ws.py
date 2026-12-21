"""WebSocket endpoint: /ws/games/{code}?token=... | team_token=... | screen_token=..."""

import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.api.rate_limits import client_ip
from app.engine.clock import to_ms
from app.engine.errors import EngineError
from app.engine.state import Role
from app.realtime.connections import Connection, TooManyConnections
from app.realtime.hub import GameHub
from app.realtime.protocol import (
    PING,
    Envelope,
    UnknownMessageType,
    error_message,
    message,
    parse_command,
    short_validation_error,
)
from app.realtime.rate_limit import TokenBucket
from app.realtime.state_loader import GameStateLost
from app.realtime.ws_auth import CloseCode, WsAuthError, authenticate

logger = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/ws/games/{code}")
async def game_socket(websocket: WebSocket, code: str) -> None:
    app = websocket.app
    settings = app.state.settings
    hub: GameHub = app.state.hub

    # Accept first: only an accepted socket can be closed with our own code and reason.
    await websocket.accept()

    # A browser always sends Origin. A page on another site must not use the socket, even if
    # it got hold of a token (audit A-08). Scripts and tests send no Origin and are let through.
    origin = websocket.headers.get("origin")
    if origin is not None and origin.rstrip("/") not in settings.frontend_origins:
        logger.warning(
            "WebSocket refused: Origin %r is not in FRONTEND_ORIGIN %s",
            origin,
            settings.frontend_origins,
        )
        await websocket.close(code=CloseCode.FORBIDDEN, reason="Origin not allowed")
        return

    # Before the token check, so guessing tokens costs no database queries.
    limiter = app.state.ws_handshake_limiter
    ip = client_ip(websocket)
    if not limiter.allow(ip):
        reason = f"Too many new connections, try again in {limiter.retry_after(ip)} s"
        logger.info("WebSocket refused with %s: %s", CloseCode.TOO_MANY_HANDSHAKES, reason)
        await websocket.close(code=CloseCode.TOO_MANY_HANDSHAKES, reason=reason)
        return

    try:
        async with app.state.sessionmaker() as session:
            identity = await authenticate(session, settings, code, dict(websocket.query_params))
    except WsAuthError as error:
        await websocket.close(code=error.close_code, reason=error.reason)
        return

    connection = Connection(
        websocket=websocket,
        game_id=identity.game_id,
        actor=identity.actor,
        rate_limiter=TokenBucket(settings.ws_messages_per_second),
    )
    try:
        await hub.connect(connection)
    except GameStateLost as error:
        await websocket.close(code=CloseCode.GAME_STATE_LOST, reason=str(error)[:120])
        return
    except TooManyConnections as error:
        logger.info(
            "WebSocket refused with %s for game %s: %s",
            CloseCode.TOO_MANY_CONNECTIONS,
            connection.game_id,
            error,
        )
        await websocket.close(code=CloseCode.TOO_MANY_CONNECTIONS, reason=str(error))
        return
    except WebSocketDisconnect:
        return  # the client is already gone: nothing to clean up, nothing to log

    try:
        while True:
            raw = await websocket.receive_text()
            reply = await _handle_text(hub, connection, raw, settings.ws_max_message_bytes)
            if reply is not None:
                await connection.send(reply)
    except WebSocketDisconnect:
        pass
    finally:
        hub.disconnect(connection)


async def _handle_text(hub: GameHub, connection: Connection, raw: str, max_bytes: int):
    """Returns a direct reply for the sender, or None. Never raises for bad input."""
    if len(raw.encode("utf-8")) > max_bytes:
        return error_message("message_too_large", f"Max {max_bytes} bytes")
    if not connection.rate_limiter.allow():
        return error_message("rate_limited", "Too many messages, slow down")

    try:
        envelope = Envelope.model_validate(json.loads(raw))
    except json.JSONDecodeError:
        return error_message("invalid_json", "Message is not valid JSON")
    except ValidationError as error:
        return error_message("invalid_message", short_validation_error(error))

    if envelope.type == PING:
        return message("pong", {"server_now": to_ms(hub.clock.now())})

    try:
        command = parse_command(envelope)
    except UnknownMessageType:
        return error_message("unknown_type", f"Unknown message type '{envelope.type}'")
    except ValidationError as error:
        return error_message("invalid_message", short_validation_error(error))

    try:
        await hub.handle(connection.game_id, connection.actor, command)
    except EngineError as error:
        if envelope.type == "submit_answer" and connection.actor.role == Role.TEAM:
            # Answers get their own, friendlier rejection message.
            return message(
                "answer_rejected",
                {"reason": error.code.value, "message": error.message},
            )
        return error_message(error.code.value, error.message)
    except GameStateLost as error:
        return error_message("game_state_lost", str(error))
    except Exception:
        logger.exception("Failed to handle %s in game %s", envelope.type, connection.game_id)
        return error_message("internal_error", "Something went wrong, try again")
    return None
