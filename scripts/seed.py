"""Creates a demo host and a demo quiz (2 rounds x 5 general-knowledge questions, Ukrainian).

Works through the public REST API, so it seeds a local server and a deployed one alike.

    python scripts/seed.py
    python scripts/seed.py --api https://quiz-api.example.com --email me@example.com
    (without --password, a non-local API asks for the password, hidden)

Run it twice and it reuses the account and skips the quiz if it already exists.
Requires: httpx (in backend/requirements-dev.txt).
"""

import argparse
import getpass
import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

QUIZ_TITLE = "Демо-квіз: загальна ерудиція"

ROUNDS: list[tuple[str, list[dict[str, Any]]]] = [
    (
        "Україна",
        [
            {
                "text": "Яке місто є столицею України?",
                "correct_answer": "Київ",
                "accepted_variants": ["Kyiv"],
                "explanation": "Київ — столиця України й одне з найдавніших міст Східної Європи.",
            },
            {
                "text": "Хто написав «Енеїду» — перший твір нової української літератури?",
                "correct_answer": "Іван Котляревський",
                "accepted_variants": ["Котляревський"],
                "explanation": "Перші частини «Енеїди» вийшли друком 1798 року.",
            },
            {
                "text": "Яка найдовша річка в межах України?",
                "correct_answer": "Дніпро",
                "accepted_variants": [],
                "explanation": "Дніпро перетинає Україну з півночі на південь.",
            },
            {
                "text": "У якому році Україна проголосила незалежність?",
                "correct_answer": "1991",
                "accepted_variants": [],
                "explanation": "Акт проголошення незалежності ухвалено 24 серпня 1991 року.",
            },
            {
                "text": "Яка гора — найвища в Україні?",
                "correct_answer": "Говерла",
                "accepted_variants": [],
                "explanation": "Говерла в Українських Карпатах сягає 2061 метра.",
            },
        ],
    ),
    (
        "Світ і наука",
        [
            {
                "text": "Яка планета Сонячної системи найближча до Сонця?",
                "correct_answer": "Меркурій",
                "accepted_variants": [],
                "explanation": None,
            },
            {
                "text": "Який хімічний символ має золото?",
                "correct_answer": "Au",
                "accepted_variants": [],
                "explanation": "Від латинського aurum.",
            },
            {
                "text": "Який океан найбільший на Землі?",
                "correct_answer": "Тихий",
                "accepted_variants": ["Тихий океан"],
                "explanation": None,
            },
            {
                "text": "Хто написав «Гамлета»?",
                "correct_answer": "Вільям Шекспір",
                "accepted_variants": ["Шекспір"],
                "explanation": None,
            },
            {
                "text": "Яка планета найбільша в Сонячній системі?",
                "correct_answer": "Юпітер",
                "accepted_variants": [],
                "explanation": None,
            },
        ],
    ),
]


class SeedError(RuntimeError):
    """The API answered with an unexpected status."""

    def __init__(self, response: httpx.Response) -> None:
        super().__init__(f"Error {response.status_code}: {response.text}")


def expect(response: httpx.Response, *statuses: int) -> httpx.Response:
    if response.status_code not in statuses:
        raise SeedError(response)
    return response


@dataclass(frozen=True)
class SeedResult:
    quiz_id: int
    created: bool  # False: the quiz already existed and nothing was changed


def get_token(api: httpx.Client, email: str, password: str, name: str) -> str:
    response = api.post(
        "/auth/register",
        json={"email": email, "password": password, "display_name": name},
    )
    if response.status_code == 409:  # account exists: log in instead
        response = api.post("/auth/login", json={"email": email, "password": password})
    # The token comes as an httpOnly cookie (S-08); a script reads it and sends it as a
    # Bearer header, and drops the cookies so nothing else rides on them.
    token = expect(response, 200, 201).cookies["qn_access"]
    api.cookies.clear()
    return str(token)


def seed(api: httpx.Client, email: str, password: str, name: str) -> SeedResult:
    """Creates the demo host (or logs in) and the demo quiz, unless it already exists.

    `api` is any httpx.Client with a base URL: a real server or a test client.
    """
    token = get_token(api, email, password, name)
    headers = {"Authorization": f"Bearer {token}"}

    existing = expect(api.get("/quizzes", headers=headers), 200).json()
    for quiz in existing:
        if quiz["title"] == QUIZ_TITLE:
            return SeedResult(quiz_id=quiz["id"], created=False)

    quiz = api.post(
        "/quizzes",
        json={
            "title": QUIZ_TITLE,
            "description": "10 питань для першої гри",
            "default_answer_time_sec": 45,
        },
        headers=headers,
    )
    quiz_id = expect(quiz, 201).json()["id"]

    for round_title, questions in ROUNDS:
        round_ = api.post(
            f"/quizzes/{quiz_id}/rounds", json={"title": round_title}, headers=headers
        )
        round_id = expect(round_, 201).json()["id"]
        for question in questions:
            expect(api.post(f"/rounds/{round_id}/questions", json=question, headers=headers), 201)

    return SeedResult(quiz_id=quiz_id, created=True)


DEMO_PASSWORD = "demo-password-123"


def choose_password(
    api: str, given: str | None, environ: Mapping[str, str], ask: Callable[[str], str]
) -> tuple[str, bool]:
    """(password, may it be printed). --password, else SEED_PASSWORD (bootstrap_windows.ps1
    puts the hidden input there), else the demo password for a local API, else a hidden
    prompt: a real server's password never goes into the shell history."""
    if given:
        return given, False
    if environ.get("SEED_PASSWORD"):
        return environ["SEED_PASSWORD"], False
    host = urlsplit(api).hostname or ""
    if host in {"localhost", "127.0.0.1"}:
        return DEMO_PASSWORD, True
    return ask("Password for the host (hidden): "), False


def utf8_output() -> None:
    """Windows gives a captured stdout its ANSI code page (cp1252), which has no Cyrillic:
    print the quiz title in UTF-8 whatever the console or pipe is."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    utf8_output()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api", default="http://localhost:8000", help="API base URL")
    parser.add_argument("--email", default="demo@example.com")
    parser.add_argument(
        "--password",
        help="only for a local API; otherwise SEED_PASSWORD or a hidden prompt",
    )
    parser.add_argument("--name", default="Демо-ведучий")
    args = parser.parse_args()
    password, printable = choose_password(args.api, args.password, os.environ, getpass.getpass)

    try:
        with httpx.Client(base_url=args.api.rstrip("/"), timeout=15) as api:
            result = seed(api, args.email, password, args.name)
    except SeedError as error:
        print(error, file=sys.stderr)
        sys.exit(1)

    if not result.created:
        print(f"Quiz «{QUIZ_TITLE}» already exists for {args.email}: nothing to do.")
        return
    total = sum(len(q) for _, q in ROUNDS)
    print(f"Created «{QUIZ_TITLE}» (id {result.quiz_id}): {len(ROUNDS)} rounds, {total} questions.")
    shown = password if printable else "(your password)"
    print(f"Log in at /host/login with {args.email} / {shown}")


if __name__ == "__main__":
    main()
