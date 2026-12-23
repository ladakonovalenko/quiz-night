"""The game WebSocket: /ws/games/{code}?token=... | team_token=... | screen_token=...

One consumer per open socket. It joins the Channels group of its game, gets a snapshot
from the hub, then forwards incoming messages to the hub as engine commands and outgoing
group events to the browser — only those meant for its role (and team).
"""

import dataclasses
import json
import logging
import time
from collections.abc import Awaitable
from datetime import datetime
from typing import Any
from urllib.parse import parse_qsl

import django.db
import psycopg
import redis.exceptions
from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from pydantic import ValidationError

from common.client_ip import client_ip_from_scope
from common.metrics import ANSWER_REJECTIONS, ANSWERS, WS_COMMAND_SECONDS
from common.observability import game_code_var
from common.runtime import SCOPE_KEY, Runtime
from games.engine import commands as c
from games.engine.clock import to_ms
from games.engine.errors import EngineError
from games.engine.state import Role
from realtime.broadcast import decode_batch
from realtime.connections import Connection, TooManyConnections
from realtime.hub import GameHub
from realtime.protocol import (
    PING,
    Envelope,
    UnknownMessageType,
    error_message,
    message,
    parse_command,
    short_validation_error,
)
from realtime.rate_limit import TokenBucket
from realtime.redis_store import LockTimeout
from realtime.state_loader import GameStateLost
from realtime.ws_auth import CloseCode, WsAuthError

logger = logging.getLogger(__name__)

# Errors that mean "storage did not answer", not "a bug": Postgres (connecting, the pool,
# a dropped connection) and Redis (connecting, a timeout, the game lock).
UNAVAILABLE: tuple[type[BaseException], ...] = (
    redis.exceptions.ConnectionError,
    redis.exceptions.TimeoutError,
    psycopg.OperationalError,  # includes psycopg_pool.PoolTimeout
    django.db.OperationalError,
    django.db.InterfaceError,
    LockTimeout,
)


def _header(scope: dict[str, Any], name: bytes) -> str | None:
    for key, value in scope.get("headers") or []:
        if key == name:
            return str(value.decode("latin-1"))
    return None


class GameConsumer(AsyncWebsocketConsumer):
    connection: Connection | None = None

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        # Each app instance has its own channel layer (tests run two "instances").
        self.channel_layer_alias = scope[SCOPE_KEY].services["layer_alias"]
        try:
            await super().__call__(scope, receive, send)
        finally:
            # Also when the task is cancelled (server shutdown, a test client leaving):
            # the connection slot must be freed even if no disconnect event was handled.
            self._forget()

    def _forget(self) -> None:
        """Unregisters from the hub. Synchronous: it cannot be interrupted halfway."""
        if self.connection is not None:
            self.hub.disconnect(self.connection)
            self.connection = None

    @property
    def runtime(self) -> Runtime:
        return self.scope[SCOPE_KEY]

    @property
    def hub(self) -> GameHub:
        return self.runtime.services["hub"]

    # ---------- connect ----------

    async def connect(self) -> None:
        # This consumer's task: every log line from here on names the game.
        game_code_var.set(str(self.scope["url_route"]["kwargs"]["code"]).upper()[:12])
        settings = self.runtime.settings
        # Accept first: only an accepted socket can be closed with our own code and reason.
        headers = [(b"x-quiz-instance", settings.instance_name.encode())]
        await self.accept(headers=headers if settings.instance_name else None)

        # A browser always sends Origin. A page on another site must not use the socket,
        # even with a stolen token (audit A-08). Scripts send no Origin and are let through.
        origin = _header(self.scope, b"origin")
        if origin is not None and origin.rstrip("/") not in settings.frontend_origins:
            logger.warning(
                "WebSocket refused: Origin %r is not in FRONTEND_ORIGIN %s",
                origin,
                settings.frontend_origins,
            )
            await self.close(code=CloseCode.FORBIDDEN, reason="Origin not allowed")
            return

        # Before the token check, so guessing tokens costs no database queries.
        limiter = self.runtime.services["ws_handshake_limiter"]
        ip = client_ip_from_scope(self.scope, settings.trusted_proxy_hops)
        # The Redis-backed window makes a (fast) blocking call: keep it off the event loop.
        if not await sync_to_async(limiter.allow, thread_sensitive=False)(ip):
            reason = f"Too many new connections, try again in {limiter.retry_after(ip)} s"
            logger.info("WebSocket refused with %s: %s", CloseCode.TOO_MANY_HANDSHAKES, reason)
            await self.close(code=CloseCode.TOO_MANY_HANDSHAKES, reason=reason)
            return

        code = self.scope["url_route"]["kwargs"]["code"]
        query = dict(parse_qsl(self.scope.get("query_string", b"").decode("latin-1")))
        try:
            tickets = self.runtime.services["ws_tickets"]
            identity = await self.hub.database.authenticate(  # type: ignore[attr-defined]
                code, query, tickets.redeem
            )
        except WsAuthError as error:
            await self.close(code=error.close_code, reason=error.reason)
            return

        connection = Connection(
            sender=self._send_json,
            game_id=identity.game_id,
            actor=identity.actor,
            rate_limiter=TokenBucket(settings.ws_messages_per_second),
        )
        group = self.runtime.services["broadcaster"].group(connection.game_id)
        # Join the group BEFORE the snapshot: events of later versions are not missed;
        # events already contained in the snapshot are dropped by their version.
        await self.channel_layer.group_add(group, self.channel_name)
        try:
            await self.hub.connect(connection)
        except GameStateLost as error:
            await self._refuse(group, CloseCode.GAME_STATE_LOST, str(error)[:120])
            return
        except TooManyConnections as error:
            logger.info(
                "WebSocket refused with %s for game %s: %s",
                CloseCode.TOO_MANY_CONNECTIONS,
                connection.game_id,
                error,
            )
            await self._refuse(group, CloseCode.TOO_MANY_CONNECTIONS, str(error))
            return
        except BaseException:
            # Anything else (the client left during the snapshot, an outage): leave the
            # group before the error ends this consumer, or the group keeps a dead
            # channel and the layer queues every later event for it (audit C-01).
            await self.channel_layer.group_discard(group, self.channel_name)
            raise
        self.connection = connection
        self.group = group

    async def _refuse(self, group: str, code: int, reason: str) -> None:
        await self.channel_layer.group_discard(group, self.channel_name)
        await self.close(code=code, reason=reason)

    async def websocket_disconnect(self, message: dict[str, Any]) -> None:
        self._forget()  # first, before anything that awaits
        await super().websocket_disconnect(message)

    async def disconnect(self, code: int) -> None:
        group = getattr(self, "group", None)
        if group is not None:
            await self.channel_layer.group_discard(group, self.channel_name)

    async def _send_json(self, data: dict[str, Any]) -> None:
        await self.send(text_data=json.dumps(data, ensure_ascii=False, separators=(",", ":")))

    # ---------- incoming ----------

    async def receive(self, text_data: str | None = None, bytes_data: bytes | None = None) -> None:
        if self.connection is None:
            return
        received_at = self.hub.clock.now()  # before any waiting: when it reached us
        raw = text_data if text_data is not None else (bytes_data or b"").decode("utf-8", "replace")
        reply = await self._handle_text(self.connection, raw, received_at)
        if reply is not None:
            await self._send_json(reply)

    async def _handle_text(
        self, connection: Connection, raw: str, received_at: datetime
    ) -> dict[str, Any] | None:
        """A direct reply for the sender, or None. Never raises for bad input."""
        max_bytes = self.runtime.settings.ws_max_message_bytes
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
            return message("pong", {"server_now": to_ms(self.hub.clock.now())})
        try:
            command = parse_command(envelope)
        except UnknownMessageType:
            return error_message("unknown_type", f"Unknown message type '{envelope.type}'")
        except ValidationError as error:
            return error_message("invalid_message", short_validation_error(error))

        is_answer = envelope.type == "submit_answer" and connection.actor.role == Role.TEAM
        in_flight = isinstance(command, c.SubmitAnswer) and is_answer
        if isinstance(command, c.SubmitAnswer):
            command = dataclasses.replace(command, received_at=received_at)
        if in_flight:
            # Counted only if counting worked: a Redis blip must not lose the answer.
            in_flight = await self._safely(self.hub.answer_arrived(connection.game_id))
        started = time.perf_counter()
        try:
            await self.hub.handle(connection.game_id, connection.actor, command)
            if is_answer:
                ANSWERS.labels("accepted").inc()
        except EngineError as error:
            if is_answer:
                ANSWERS.labels("rejected").inc()
                await self._count_rejection(connection, command, error, received_at)
                # Answers get their own, friendlier rejection message.
                return message(
                    "answer_rejected", {"reason": error.code.value, "message": error.message}
                )
            return error_message(error.code.value, error.message)
        except GameStateLost as error:
            return error_message("game_state_lost", str(error))
        except UNAVAILABLE as error:
            # Postgres or Redis did not answer in time (R-02): say so, so the phone can
            # retry, instead of a generic error after a long wait.
            logger.warning(
                "Storage unavailable for %s in game %s: %r",
                envelope.type,
                connection.game_id,
                error,
            )
            return error_message(
                "service_unavailable", "The game cannot reach its storage, try again"
            )
        except Exception:
            logger.exception("Failed to handle %s in game %s", envelope.type, connection.game_id)
            return error_message("internal_error", "Something went wrong, try again")
        finally:
            WS_COMMAND_SECONDS.labels(envelope.type).observe(time.perf_counter() - started)
            if in_flight:  # a miss only delays a review, by at most a few seconds
                await self._safely(self.hub.answer_done(connection.game_id))
        return None

    @staticmethod
    async def _safely(step: Awaitable[None]) -> bool:
        try:
            await step
        except Exception:
            logger.warning("Counting an answer in flight failed", exc_info=True)
            return False
        return True

    async def _count_rejection(
        self, connection: Connection, command: object, error: EngineError, received_at: datetime
    ) -> None:
        """Was a rejected answer late when it reached us, or did it become late waiting?"""
        arrived = "unknown"
        if isinstance(command, c.SubmitAnswer):
            try:
                deadline = await self.hub.question_deadline(connection.game_id, command.question_id)
            except Exception:  # only a metric: never fail the reply because of it
                deadline = None
            if deadline is not None:
                arrived = "before_deadline" if received_at < deadline else "after_deadline"
        ANSWER_REJECTIONS.labels(error.code.value, arrived).inc()

    # ---------- outgoing (group events) ----------

    async def game_batch(self, event: dict[str, Any]) -> None:
        connection = self.connection
        if connection is None:
            return
        game_id, version, messages = decode_batch(event["batch"])
        for outgoing in messages:
            if connection.wants(outgoing, version):
                await self._send_json(message(outgoing.type, outgoing.payload))
