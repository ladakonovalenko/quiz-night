"""Contract check: run the same REST and WebSocket scenario against two servers and diff.

Used in the audit after the FastAPI → Django migration (docs/AUDIT_REPORT.md):

    python scripts/contract_check.py --old http://localhost:8100 --new http://localhost:8200

Both servers need a fresh database, STATE_STORE=memory, the same FRONTEND_ORIGIN and
default limits. Ids, tokens, game codes and times are replaced by placeholders before
comparing, so only the shape and the values that matter are compared. Exit code 1 if
anything differs; every difference is printed with the step that produced it.

Requires: httpx and websockets (backend/requirements-dev.txt).
"""

import argparse
import asyncio
import json
import re
import sys
import uuid
from typing import Any

import httpx
import websockets

ORIGIN = "http://localhost:5173"
ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")


class Recorder:
    """Collects (step, value) pairs with ids/tokens/times replaced by stable names."""

    def __init__(self) -> None:
        self.steps: list[tuple[str, Any]] = []
        self.names: dict[str, str] = {}

    def name(self, kind: str, value: object) -> str:
        key = f"{kind}:{value}"
        if key not in self.names:
            self.names[key] = f"<{kind}{sum(k.startswith(kind + ':') for k in self.names) + 1}>"
        return self.names[key]

    def normalize(self, value: Any, key: str = "") -> Any:
        if isinstance(value, dict):
            return {k: self.normalize(v, k) for k, v in sorted(value.items())}
        if isinstance(value, list):
            items = [self.normalize(v, key) for v in value]
            return items
        if isinstance(value, str):
            if key in {"access_token", "team_token", "screen_token", "token"}:
                return "<token>"
            if key in {"code", "game_code"} and re.fullmatch(r"[A-Z0-9]{6}", value):
                return self.name("code", value)
            if ISO.match(value):
                return "<time>"
            if "@" in value:  # emails carry the run's random part
                return re.sub(r"[0-9a-f]{8}", "<run>", value)
            if key == "id" and re.fullmatch(r"[0-9a-f]{8,}", value):  # group ids
                return self.name("group", value)
            return value
        if isinstance(value, int) and not isinstance(value, bool):
            if key in {"server_now", "ends_at", "remaining_ms"}:
                return "<ms>"
            if key == "id" or key.endswith("_id"):
                return self.name(key.removesuffix("_id") or "id", value)
            if key == "team_ids":
                return self.name("team", value)
        return value

    def add(self, step: str, value: Any) -> None:
        self.steps.append((step, self.normalize(value)))


async def run_limits(base: str) -> list[tuple[str, Any]]:
    """Default limits: 10 logins per minute per IP, then 429 (servers with default env)."""
    rec = Recorder()
    async with httpx.AsyncClient(base_url=base, timeout=10) as http:
        statuses = []
        for _ in range(11):
            r = await http.post(
                "/auth/login", json={"email": "x@e.com", "password": "wrong-pass-1"}
            )
            statuses.append(r.status_code)
        rec.add("limit:login", statuses)
        rec.add("limit:login:body", {"body": r.json(), "retry-after": r.headers.get("retry-after")})
        statuses = []
        for i in range(62):
            r = await http.post("/join/ZZZZZZ", json={"name": f"t{i}"})
            statuses.append(r.status_code)
        rec.add("limit:join", statuses[-3:])
    return rec.steps


async def run(base: str) -> list[tuple[str, Any]]:
    rec = Recorder()
    ws_base = base.replace("http", "ws", 1)
    unique = uuid.uuid4().hex[:8]

    async with httpx.AsyncClient(base_url=base, timeout=10) as http:

        async def call(step: str, method: str, path: str, **kw: Any) -> httpx.Response:
            r = await http.request(method, path, **kw)
            try:
                body: Any = r.json()
            except ValueError:
                body = r.text[:80]
            interesting = {
                h: r.headers.get(h)
                # "Allow" is left out: DRF adds it to every response (finding P-03).
                for h in ("access-control-allow-origin", "www-authenticate")
                if r.headers.get(h)
            }
            rec.add(step, {"status": r.status_code, "body": body, "headers": interesting})
            return r

        # ---------- auth ----------
        await call("health", "GET", "/health")
        email = f"Host-{unique}@Example.com"
        r = await call(
            "register",
            "POST",
            "/auth/register",
            json={"email": email, "password": "password-123", "display_name": "  Ведуча   Оля "},
        )
        token = host_token(http, r)
        H = {"Authorization": f"Bearer {token}"}
        for label, body in [
            ("dup-case", {"email": email.lower(), "password": "password-123", "display_name": "X"}),
            ("short-pw", {"email": f"a{unique}@e.com", "password": "short", "display_name": "X"}),
            ("bad-email", {"email": "nope", "password": "password-123", "display_name": "X"}),
            (
                "pw-73-bytes",
                {"email": f"b{unique}@e.com", "password": "я" * 37, "display_name": "X"},
            ),
            (
                "blank-name",
                {"email": f"c{unique}@e.com", "password": "password-123", "display_name": "   "},
            ),
            (
                "extra-field",
                {
                    "email": f"d{unique}@e.com",
                    "password": "password-123",
                    "display_name": "X",
                    "admin": True,
                },
            ),
            ("missing", {"email": f"e{unique}@e.com"}),
            ("wrong-types", {"email": 5, "password": ["x"], "display_name": None}),
        ]:
            await call(f"register:{label}", "POST", "/auth/register", json=body)
        await call("register:not-object", "POST", "/auth/register", json=[1, 2])
        await call(
            "register:broken-json",
            "POST",
            "/auth/register",
            content=b"{bad",
            headers={"Content-Type": "application/json"},
        )
        await call(
            "login",
            "POST",
            "/auth/login",
            json={"email": email.upper(), "password": "password-123"},
        )
        await call(
            "login:wrong", "POST", "/auth/login", json={"email": email, "password": "password-999"}
        )
        await call(
            "login:unknown",
            "POST",
            "/auth/login",
            json={"email": "x@nowhere.com", "password": "password-123"},
        )
        await call("me", "GET", "/auth/me", headers=H)
        await call("me:none", "GET", "/auth/me")
        await call("me:garbage", "GET", "/auth/me", headers={"Authorization": "Bearer abc"})
        await call("me:basic", "GET", "/auth/me", headers={"Authorization": "Basic abc"})
        await call("me:bearer-only", "GET", "/auth/me", headers={"Authorization": "Bearer"})

        r2 = await http.post(
            "/auth/register",
            json={
                "email": f"other-{unique}@example.com",
                "password": "password-123",
                "display_name": "Other",
            },
        )
        H2 = {"Authorization": f"Bearer {host_token(http, r2)}"}

        # ---------- quizzes ----------
        await call("quizzes:empty", "GET", "/quizzes", headers=H)
        await call("quizzes:no-token", "GET", "/quizzes")
        quiz = (
            await call("quiz:create", "POST", "/quizzes", headers=H, json={"title": "  Квіз  "})
        ).json()
        qid = quiz["id"]
        for label, body in [
            ("empty-title", {"title": ""}),
            ("long-title", {"title": "x" * 121}),
            ("time-4", {"title": "t", "default_answer_time_sec": 4}),
            ("time-601", {"title": "t", "default_answer_time_sec": 601}),
            ("threshold-49", {"title": "t", "similarity_threshold": 49}),
            ("threshold-str", {"title": "t", "similarity_threshold": "85"}),
            ("desc-long", {"title": "t", "description": "d" * 1001}),
            ("desc-blank", {"title": "t", "description": "   "}),
            ("bool-time", {"title": "t", "default_answer_time_sec": True}),
        ]:
            await call(f"quiz:create:{label}", "POST", "/quizzes", headers=H, json=body)
        await call("quiz:get", "GET", f"/quizzes/{qid}", headers=H)
        await call("quiz:get:foreign", "GET", f"/quizzes/{qid}", headers=H2)
        await call("quiz:get:missing", "GET", "/quizzes/999999", headers=H)
        await call("quiz:get:abc", "GET", "/quizzes/abc", headers=H)
        await call(
            "quiz:patch", "PATCH", f"/quizzes/{qid}", headers=H, json={"description": "Опис"}
        )
        await call(
            "quiz:patch:null-title", "PATCH", f"/quizzes/{qid}", headers=H, json={"title": None}
        )
        await call(
            "quiz:patch:clear-desc",
            "PATCH",
            f"/quizzes/{qid}",
            headers=H,
            json={"description": None},
        )
        await call(
            "quiz:patch:unknown", "PATCH", f"/quizzes/{qid}", headers=H, json={"color": "red"}
        )
        await call("quiz:patch:empty", "PATCH", f"/quizzes/{qid}", headers=H, json={})
        await call("quiz:put", "PUT", f"/quizzes/{qid}", headers=H, json={"title": "x"})

        # ---------- rounds ----------
        r1 = (
            await call(
                "round:create",
                "POST",
                f"/quizzes/{qid}/rounds",
                headers=H,
                json={"title": "Раунд 1"},
            )
        ).json()
        r2b = (
            await call(
                "round:create2",
                "POST",
                f"/quizzes/{qid}/rounds",
                headers=H,
                json={"title": "Раунд 2"},
            )
        ).json()
        r3 = (
            await call(
                "round:create3",
                "POST",
                f"/quizzes/{qid}/rounds",
                headers=H,
                json={"title": "Раунд 3"},
            )
        ).json()
        await call(
            "round:create:blank", "POST", f"/quizzes/{qid}/rounds", headers=H, json={"title": " "}
        )
        await call(
            "round:create:foreign",
            "POST",
            f"/quizzes/{qid}/rounds",
            headers=H2,
            json={"title": "x"},
        )
        await call(
            "round:patch", "PATCH", f"/rounds/{r1['id']}", headers=H, json={"title": "Перший"}
        )
        ids = [r3["id"], r1["id"], r2b["id"]]
        await call(
            "round:order", "PUT", f"/quizzes/{qid}/rounds/order", headers=H, json={"ids": ids}
        )
        await call(
            "round:order:missing",
            "PUT",
            f"/quizzes/{qid}/rounds/order",
            headers=H,
            json={"ids": ids[:2]},
        )
        await call(
            "round:order:dup",
            "PUT",
            f"/quizzes/{qid}/rounds/order",
            headers=H,
            json={"ids": [ids[0], ids[0], ids[1]]},
        )
        await call(
            "round:order:alien",
            "PUT",
            f"/quizzes/{qid}/rounds/order",
            headers=H,
            json={"ids": [ids[0], ids[1], 999999]},
        )
        await call("round:delete", "DELETE", f"/rounds/{r3['id']}", headers=H)
        await call("quiz:after-round-delete", "GET", f"/quizzes/{qid}", headers=H)

        # ---------- questions ----------
        rid = r1["id"]
        full = {
            "text": "Хто написав «Кобзар»?\nПідказка",
            "correct_answer": "Шевченко",
            "accepted_variants": ["Т. Шевченко", "т. шевченко", "Тарас Шевченко", "шевченко"],
            "answer_time_sec": 10,
            "points": 2,
            "explanation": "1840 рік",
        }
        q1 = (
            await call("question:create", "POST", f"/rounds/{rid}/questions", headers=H, json=full)
        ).json()
        q2 = (
            await call(
                "question:create2",
                "POST",
                f"/rounds/{rid}/questions",
                headers=H,
                json={"text": "Столиця?", "correct_answer": "Київ"},
            )
        ).json()
        for label, body in [
            ("points-11", {"text": "t", "correct_answer": "a", "points": 11}),
            ("time-4", {"text": "t", "correct_answer": "a", "answer_time_sec": 4}),
            ("empty-answer", {"text": "t", "correct_answer": ""}),
            ("long-text", {"text": "t" * 1001, "correct_answer": "a"}),
            (
                "too-many-variants",
                {
                    "text": "t",
                    "correct_answer": "a",
                    "accepted_variants": [f"v{i}" for i in range(21)],
                },
            ),
            (
                "variant-long",
                {"text": "t", "correct_answer": "a", "accepted_variants": ["v" * 201]},
            ),
            ("empty-text", {"text": "", "correct_answer": "a"}),
        ]:
            await call(
                f"question:create:{label}", "POST", f"/rounds/{rid}/questions", headers=H, json=body
            )
        await call(
            "question:patch",
            "PATCH",
            f"/questions/{q2['id']}",
            headers=H,
            json={"accepted_variants": ["Kyiv", "київ"], "answer_time_sec": None},
        )
        await call(
            "question:patch:foreign",
            "PATCH",
            f"/questions/{q2['id']}",
            headers=H2,
            json={"points": 3},
        )
        await call(
            "question:order",
            "PUT",
            f"/rounds/{rid}/questions/order",
            headers=H,
            json={"ids": [q2["id"], q1["id"]]},
        )
        q3 = (
            await http.post(
                f"/rounds/{rid}/questions",
                headers=H,
                json={"text": "Видалити", "correct_answer": "x"},
            )
        ).json()
        await call("question:delete", "DELETE", f"/questions/{q3['id']}", headers=H)
        await call("quizzes:list", "GET", "/quizzes", headers=H)
        await call("quizzes:list:other", "GET", "/quizzes", headers=H2)
        await call("quizzes:list:paged", "GET", "/quizzes?limit=1&offset=0", headers=H)

        # ---------- games ----------
        empty = (await http.post("/quizzes", headers=H, json={"title": "Порожній"})).json()
        await call(
            "game:create:empty-quiz", "POST", "/games", headers=H, json={"quiz_id": empty["id"]}
        )
        await call("game:create:foreign-quiz", "POST", "/games", headers=H2, json={"quiz_id": qid})
        await call("game:create:bad", "POST", "/games", headers=H, json={"quiz_id": "x"})
        game = (
            await call(
                "game:create",
                "POST",
                "/games",
                headers=H,
                json={"quiz_id": qid, "venue_name": "  Бар  "},
            )
        ).json()
        gid, code, screen_token = game["id"], game["code"], game["screen_token"]
        await call("games:list", "GET", "/games", headers=H)
        await call("game:get", "GET", f"/games/{gid}", headers=H)
        await call("game:get:foreign", "GET", f"/games/{gid}", headers=H2)
        await call("game:teams:empty", "GET", f"/games/{gid}/teams", headers=H)
        await call("quiz:delete:has-games", "DELETE", f"/quizzes/{qid}", headers=H)

        # ---------- join ----------
        await call("join:info", "GET", f"/join/{code}")
        await call("join:info:lower", "GET", f"/join/{code.lower()}")
        await call("join:info:spaces", "GET", f"/join/%20{code}%20")
        await call("join:info:unknown", "GET", "/join/ZZZZZZ")
        await call("join:info:bad", "GET", "/join/abc")
        cats = (
            await call("join:cats", "POST", f"/join/{code}", json={"name": "  Котики  "})
        ).json()
        await call("join:dup", "POST", f"/join/{code}", json={"name": "котики"})
        await call("join:lookalike", "POST", f"/join/{code}", json={"name": "Kотики"})
        await call("join:invisible", "POST", f"/join/{code}", json={"name": "Сови\u200b"})
        await call("join:rtl", "POST", f"/join/{code}", json={"name": "\u202eСови"})
        await call("join:long", "POST", f"/join/{code}", json={"name": "x" * 41})
        await call("join:empty", "POST", f"/join/{code}", json={"name": "  "})
        await call("join:emoji", "POST", f"/join/{code}", json={"name": "👨‍👩‍👧 Родина"})
        owls = (await call("join:owls", "POST", f"/join/{code}", json={"name": "Сови"})).json()
        await call("game:teams", "GET", f"/games/{gid}/teams", headers=H)
        new_screen = (
            await call("screen:rotate", "POST", f"/games/{gid}/screen-token", headers=H)
        ).json()
        await call("screen:rotate:foreign", "POST", f"/games/{gid}/screen-token", headers=H2)

        # ---------- misc HTTP ----------
        await call("404", "GET", "/nope")
        await call("405", "DELETE", "/health")
        await call(
            "cors:allowed",
            "OPTIONS",
            "/quizzes",
            headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        await call(
            "cors:denied",
            "OPTIONS",
            "/quizzes",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
        )
        await call("cors:simple", "GET", "/health", headers={"Origin": ORIGIN})

        # ---------- WebSocket: connection rules ----------
        async def close_code(step: str, url: str, origin: str | None = None) -> None:
            headers = [("Origin", origin)] if origin else None
            try:
                async with websockets.connect(url, additional_headers=headers) as ws:
                    first = json.loads(await asyncio.wait_for(ws.recv(), 3))
                    rec.add(step, {"first": first["type"], "role": first["payload"].get("role")})
            except websockets.ConnectionClosed as e:
                rec.add(
                    step,
                    {
                        "close": e.rcvd.code if e.rcvd else None,
                        "reason": e.rcvd.reason if e.rcvd else None,
                    },
                )

        u = f"{ws_base}/ws/games/{code}"

        async def host_q(bearer: str = token, game: str = code) -> str:
            """The host's socket credentials: a one-time ticket where the server has them
            (Django after S-08), the JWT itself on the FastAPI version."""
            ticket = await http.post(
                "/auth/ws-ticket",
                json={"game_code": game},
                headers={"Authorization": f"Bearer {bearer}"},
            )
            if ticket.status_code == 201:
                return f"ticket={ticket.json()['ticket']}"
            return f"token={bearer}"

        await close_code("ws:no-token", u)
        await close_code("ws:two-tokens", f"{u}?{await host_q()}&team_token={cats['team_token']}")
        await close_code("ws:bad-code", f"{ws_base}/ws/games/ab?{await host_q()}")
        await close_code("ws:unknown-game", f"{ws_base}/ws/games/ZZZZZZ?{await host_q()}")
        await close_code("ws:bad-team-token", f"{u}?team_token=nope")
        await close_code("ws:old-screen-token", f"{u}?screen_token={screen_token}")
        await close_code("ws:foreign-host", f"{u}?{await host_q(H2['Authorization'][7:])}")
        await close_code("ws:evil-origin", f"{u}?{await host_q()}", "https://evil.example")
        await close_code("ws:good-origin", f"{u}?{await host_q()}", ORIGIN)
        await close_code("ws:lower-code", f"{ws_base}/ws/games/{code.lower()}?{await host_q()}")

        # ---------- WebSocket: a game ----------
        socks: dict[str, Any] = {}

        async def drain(name: str, wait: float = 0.4) -> list[Any]:
            out = []
            while True:
                try:
                    out.append(json.loads(await asyncio.wait_for(socks[name].recv(), wait)))
                except TimeoutError:
                    return out

        async def step(
            label: str, sender: str | None = None, msg: Any = None, wait: float = 0.4
        ) -> None:
            if sender:
                await socks[sender].send(msg if isinstance(msg, str) else json.dumps(msg))
            await asyncio.sleep(0.15)
            for name in ("host", "screen", "cats", "owls"):
                rec.add(f"{label}>{name}", await drain(name, wait))

        socks["host"] = await websockets.connect(f"{u}?{await host_q()}")
        socks["screen"] = await websockets.connect(f"{u}?screen_token={new_screen['screen_token']}")
        socks["cats"] = await websockets.connect(f"{u}?team_token={cats['team_token']}")
        socks["owls"] = await websockets.connect(f"{u}?team_token={owls['team_token']}")
        await step("connect")
        late = (
            await call("join:late-lobby", "POST", f"/join/{code}", json={"name": "Бобри"})
        ).json()
        await step("team_joined")

        def m(t: str, **p: Any) -> dict[str, Any]:
            return {"type": t, "payload": p}

        await step("team:host-cmd", "cats", m("host:start_game"))
        await step("screen:host-cmd", "screen", m("host:start_game"))
        await step("ping", "cats", m("ping"))
        await step("bad-json", "cats", "{nope")
        await step("unknown", "cats", m("dance"))
        await step("bad-shape", "cats", {"type": "submit_answer"})
        await step("answer-in-lobby", "cats", m("submit_answer", question_id=1, text="x"))
        await step("next-in-lobby", "host", m("host:next"))
        await step("start", "host", m("host:start_game"))
        q_now = None
        snap = (await http.get(f"/games/{gid}", headers=H)).json()
        rec.add("game:in-progress", snap)
        # the current question id comes from the team's own socket next
        socks["probe"] = await websockets.connect(f"{u}?team_token={cats['team_token']}")
        probe = json.loads(await socks["probe"].recv())
        q_now = probe["payload"]["question"]["id"]
        rec.add("reconnect:snapshot", probe)
        await socks["probe"].close()
        await step("after-probe")
        await step("answer", "cats", m("submit_answer", question_id=q_now, text="  Київ "))
        await step("answer:update", "cats", m("submit_answer", question_id=q_now, text="київ"))
        await step("answer:empty", "owls", m("submit_answer", question_id=q_now, text="   "))
        await step("answer:long", "owls", m("submit_answer", question_id=q_now, text="x" * 201))
        await step("answer:wrong-q", "owls", m("submit_answer", question_id=q_now + 999, text="x"))
        await step("answer:owls", "owls", m("submit_answer", question_id=q_now, text="Kyiv"))
        await step(
            "oversize", "owls", json.dumps(m("submit_answer", question_id=q_now, text="x" * 9000))
        )
        late_ws = await websockets.connect(f"{u}?team_token={late['team_token']}")
        rec.add("late-team:snapshot", json.loads(await late_ws.recv()))
        await late_ws.close()
        await step("reveal-too-early", "host", m("host:reveal_answer"))
        await step("close", "host", m("host:close_question"))
        await step(
            "answer-after-close", "owls", m("submit_answer", question_id=q_now, text="Львів")
        )
        await step("review", "host", m("host:open_review"))
        await step("reveal-unjudged", "host", m("host:reveal_answer"))
        await step("judge:bad", "host", m("host:judge", is_correct=True))
        await step("judge:unknown-group", "host", m("host:judge", is_correct=True, group_id="nope"))
        # Group ids come from a second host tab (its snapshot has the review groups).
        socks["host2"] = await websockets.connect(f"{u}?{await host_q()}")
        host_snap = json.loads(await socks["host2"].recv())
        rec.add("host2:snapshot", host_snap)
        groups = host_snap["payload"]["host"]["groups"]
        for i, g in enumerate(groups):
            await step(f"judge:{i}", "host", m("host:judge", is_correct=True, group_id=g["id"]))
            await drain("host2")
        await step(
            "judge:team", "host", m("host:judge", is_correct=False, team_ids=[owls["team_id"]])
        )
        await drain("host2")
        await step("reveal", "host", m("host:reveal_answer"))
        await step("leaderboard", "host", m("host:show_leaderboard"))
        await step("next", "host", m("host:next"))
        await step("finish", "host", m("host:finish"))
        await step("after-finish", "host", m("host:next"))
        rec.add("game:finished", (await http.get(f"/games/{gid}", headers=H)).json())
        await call("join:finished", "POST", f"/join/{code}", json={"name": "Пізні"})
        await call("join:info:finished", "GET", f"/join/{code}")
        await call("screen:rotate:finished", "POST", f"/games/{gid}/screen-token", headers=H)
        for s in socks.values():
            await s.close()

    return rec.steps


def diff(old: list[tuple[str, Any]], new: list[tuple[str, Any]]) -> int:
    problems = 0
    for (s1, v1), (s2, v2) in zip(old, new, strict=False):
        if s1 != s2:
            print(f"STEP ORDER differs: {s1} vs {s2}")
            return 1
        if v1 != v2:
            problems += 1
            old_text = json.dumps(v1, ensure_ascii=False)[:1500]
            new_text = json.dumps(v2, ensure_ascii=False)[:1500]
            print(f"\n### {s1}\n  old: {old_text}\n  new: {new_text}")
    if len(old) != len(new):
        print(f"step count differs: {len(old)} vs {len(new)}")
        problems += 1
    print(f"\n{len(old)} steps compared, {problems} differ")
    return problems


def host_token(http: Any, response: Any) -> str:
    """The host's access token: in the body (FastAPI) or as the qn_access cookie (Django
    after S-08). Cookies are dropped, so the next requests carry only what we send."""
    body = response.json()
    token = body.get("access_token") or response.cookies.get("qn_access")
    http.cookies.clear()
    return str(token)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--old", required=True)
    p.add_argument("--new", required=True)
    p.add_argument("--save", help="write both recordings to this JSON file")
    p.add_argument(
        "--limits",
        action="store_true",
        help="only the rate-limit scenario (servers with default limits); "
        "otherwise start the servers with REST_AUTH_PER_MINUTE=1000",
    )
    args = p.parse_args()
    scenario = run_limits if args.limits else run
    old = asyncio.run(scenario(args.old))
    new = asyncio.run(scenario(args.new))
    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            json.dump({"old": old, "new": new}, f, ensure_ascii=False, indent=1)
    return 1 if diff(old, new) else 0


if __name__ == "__main__":
    sys.exit(main())
