"""Writes the Postman collection and environment from this one readable file.

    python qa/postman/build_collection.py      # after editing the requests below
    npx newman run qa/postman/quiz-night.postman_collection.json \
        -e qa/postman/local.postman_environment.json

The host signs in with cookies, as in the browser: Postman/Newman keep the cookie jar,
and the collection's pre-request script copies the qn_csrf cookie into X-CSRF-Token
for every write (double-submit CSRF, S-08). Requests whose name starts with
"[no CSRF]" skip that, to prove the server refuses them.
"""

import json
from pathlib import Path

HERE = Path(__file__).parent

PRE_REQUEST = r"""
// Unique host per run: register/login use these.
if (!pm.collectionVariables.get('email')) {
  const unique = Date.now() + '-' + Math.floor(Math.random() * 1e6);
  pm.collectionVariables.set('email', 'newman-' + unique + '@example.com');
  pm.collectionVariables.set('password', 'night-quiz-' + Math.random().toString(36).slice(2, 12));
  pm.collectionVariables.set('team_name', 'Owls ' + unique.slice(-6));
}
// Double-submit CSRF: echo the qn_csrf cookie in a header on every write.
const write = !['GET', 'HEAD', 'OPTIONS'].includes(pm.request.method);
const csrf = pm.collectionVariables.get('csrf');
if (write && csrf && !pm.info.requestName.startsWith('[no CSRF]')) {
  pm.request.headers.upsert({ key: 'X-CSRF-Token', value: csrf });
}
"""

TEST_ALL = r"""
// Every response: keep the newest qn_csrf (it changes on sign-in and refresh).
const fresh = pm.cookies.get('qn_csrf');
if (fresh) pm.collectionVariables.set('csrf', fresh);
pm.test('answers within 2 s', () => pm.expect(pm.response.responseTime).to.be.below(2000));
if (pm.response.code !== 204 && pm.response.text().length) {
  pm.test('JSON body', () => pm.response.to.be.json);
}
// Errors always have one shape: {"error": {"code", "message"}}.
if (pm.response.code >= 400) {
  pm.test('error has code and message', () => {
    const e = pm.response.json().error;
    pm.expect(e.code).to.be.a('string');
    pm.expect(e.message).to.be.a('string');
  });
}
"""


def request(name, method, path, *, body=None, tests="", pre=""):
    item = {
        "name": name,
        "request": {
            "method": method,
            "header": [{"key": "Content-Type", "value": "application/json"}] if body else [],
            "url": {
                "raw": "{{base_url}}" + path,
                "host": ["{{base_url}}"],
                "path": [part for part in path.split("?")[0].split("/") if part],
            },
        },
        "event": [],
    }
    if body is not None:
        item["request"]["body"] = {
            "mode": "raw",
            "raw": json.dumps(body, ensure_ascii=False, indent=2),
            "options": {"raw": {"language": "json"}},
        }
    if pre:
        item["event"].append({"listen": "prerequest", "script": {"type": "text/javascript", "exec": pre.strip().splitlines()}})
    if tests:
        item["event"].append({"listen": "test", "script": {"type": "text/javascript", "exec": tests.strip().splitlines()}})
    return item


def status(code):
    return f"pm.test('status {code}', () => pm.response.to.have.status({code}));\n"


def error_code(code):
    return f"pm.test('error code {code}', () => pm.expect(pm.response.json().error.code).to.eql('{code}'));\n"


HEALTH = [
    request("Health: the process is alive", "GET", "/health",
            tests=status(200) + "pm.test('status ok', () => pm.expect(pm.response.json().status).to.eql('ok'));"),
    request("Ready: database (and Redis) reachable", "GET", "/ready",
            tests=status(200) + "pm.test('every check ok', () => Object.values(pm.response.json().checks).forEach(v => pm.expect(v).to.eql('ok')));"),
]

AUTH = [
    request("Register a host (sets cookies, no token in the body)", "POST", "/auth/register",
            body={"email": "{{email}}", "password": "{{password}}", "display_name": "Newman host"},
            tests=status(201) + """
pm.test('httpOnly session cookies are set', () => {
  pm.expect(pm.cookies.has('qn_access')).to.be.true;
  pm.expect(pm.collectionVariables.get('csrf')).to.be.a('string').and.not.empty;
});
pm.test('no token in the body', () => pm.expect(pm.response.text()).not.to.include('eyJ'));"""),
    request("Who am I (cookie)", "GET", "/auth/me",
            tests=status(200) + "pm.test('the new host', () => pm.expect(pm.response.json().email).to.eql(pm.collectionVariables.get('email')));"),
    request("Wrong password is refused", "POST", "/auth/login",
            body={"email": "{{email}}", "password": "not-the-password-123"},
            tests=status(401)),
    request("Sign in", "POST", "/auth/login",
            body={"email": "{{email}}", "password": "{{password}}"},
            tests=status(200)),
    request("[no CSRF] A write without X-CSRF-Token is refused", "POST", "/quizzes",
            body={"title": "Should not exist"},
            tests=status(403) + error_code("csrf_failed")),
]

QUIZ = [
    request("Create a quiz", "POST", "/quizzes", body={"title": "Newman night"},
            tests=status(201) + "pm.collectionVariables.set('quiz_id', pm.response.json().id);"),
    request("List quizzes contains it", "GET", "/quizzes",
            tests=status(200) + """
const list = pm.response.json();
const items = Array.isArray(list) ? list : list.results;
pm.test('the new quiz is listed', () => pm.expect(items.map(q => q.id)).to.include(Number(pm.collectionVariables.get('quiz_id'))));"""),
    request("Rename the quiz", "PATCH", "/quizzes/{{quiz_id}}", body={"title": "Newman night: final"},
            tests=status(200) + "pm.test('renamed', () => pm.expect(pm.response.json().title).to.eql('Newman night: final'));"),
    request("Add a round", "POST", "/quizzes/{{quiz_id}}/rounds", body={"title": "Round one"},
            tests=status(201) + "pm.collectionVariables.set('round_id', pm.response.json().id);"),
    request("Add a question", "POST", "/rounds/{{round_id}}/questions",
            body={"text": "Capital of Ukraine?", "correct_answer": "Kyiv", "answer_time_sec": 30},
            tests=status(201) + "pm.collectionVariables.set('question_id', pm.response.json().id);"),
    request("An unknown field is a validation error", "POST", "/rounds/{{round_id}}/questions",
            body={"text": "Typo?", "correct_answer": "x", "answer_tim_sec": 30},
            tests=status(422) + error_code("validation_error")),
    request("Edit the question", "PATCH", "/questions/{{question_id}}", body={"accepted_variants": ["Kiev"]},
            tests=status(200) + "pm.test('variant saved', () => pm.expect(pm.response.json().accepted_variants).to.eql(['Kiev']));"),
    request("Read the quiz with rounds and questions", "GET", "/quizzes/{{quiz_id}}",
            tests=status(200) + "pm.test('one round, one question', () => { const q = pm.response.json(); pm.expect(q.rounds).to.have.length(1); pm.expect(q.rounds[0].questions).to.have.length(1); });"),
]

GAME = [
    request("Create a game", "POST", "/games", body={"quiz_id": "{{quiz_id}}"},
            pre="""
// quiz_id is a number: put it into the body unquoted.
pm.request.body.raw = JSON.stringify({ quiz_id: Number(pm.collectionVariables.get('quiz_id')) });""",
            tests=status(201) + """
const g = pm.response.json();
pm.test('a 6-character code and a screen token', () => {
  pm.expect(g.code).to.match(/^[A-Z0-9]{6}$/);
  pm.expect(g.screen_token).to.be.a('string').and.not.empty;
});
pm.collectionVariables.set('game_id', g.id);
pm.collectionVariables.set('code', g.code);"""),
    request("The screen token is shown only once", "GET", "/games/{{game_id}}",
            tests=status(200) + "pm.test('no screen token', () => pm.expect(pm.response.json()).not.to.have.property('screen_token'));"),
    request("A team joins (no host cookie needed)", "POST", "/join/{{code}}", body={"name": "{{team_name}}"},
            tests=status(201) + "pm.test('team token', () => pm.expect(pm.response.json().team_token).to.be.a('string').and.not.empty);"),
    request("The same team name twice is refused", "POST", "/join/{{code}}", body={"name": "{{team_name}}"},
            tests=status(409) + error_code("team_name_taken")),
    request("An unknown code is not found", "POST", "/join/ZZZZZZ", body={"name": "Lost"},
            tests=status(404) + error_code("game_not_found")),
    request("The host sees the team", "GET", "/games/{{game_id}}/teams",
            tests=status(200) + "pm.test('one team', () => pm.expect(pm.response.json().map(t => t.name)).to.eql([pm.collectionVariables.get('team_name')]));"),
    request("One-time WebSocket ticket for the host", "POST", "/auth/ws-ticket", body={"game_code": "{{code}}"},
            tests=status(201) + "pm.test('ticket', () => pm.expect(pm.response.json().ticket).to.be.a('string').and.not.empty);"),
]

SESSION = [
    request("Refresh rotates the session", "POST", "/auth/refresh",
            pre="pm.collectionVariables.set('csrf_before', pm.collectionVariables.get('csrf'));",
            tests=status(200) + "pm.test('new CSRF value', () => pm.expect(pm.collectionVariables.get('csrf')).not.to.eql(pm.collectionVariables.get('csrf_before')));"),
    request("Sign out", "POST", "/auth/logout", tests=status(204)),
    request("After sign-out the host is unknown", "GET", "/auth/me", tests=status(401)),
]

collection = {
    "info": {
        "name": "Quiz Night API",
        "description": "REST contract checks for Quiz Night (docs/qa/TEST_PLAN.md). Generated by qa/postman/build_collection.py.",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "event": [
        {"listen": "prerequest", "script": {"type": "text/javascript", "exec": PRE_REQUEST.strip().splitlines()}},
        {"listen": "test", "script": {"type": "text/javascript", "exec": TEST_ALL.strip().splitlines()}},
    ],
    "variable": [{"key": k, "value": ""} for k in ("email", "password", "team_name", "csrf", "quiz_id", "round_id", "question_id", "game_id", "code")],
    "item": [
        {"name": "1 Health", "item": HEALTH},
        {"name": "2 Auth", "item": AUTH},
        {"name": "3 Quiz editor", "item": QUIZ},
        {"name": "4 Game and teams", "item": GAME},
        {"name": "5 Session end", "item": SESSION},
    ],
}
environment = {
    "name": "Quiz Night: local",
    "values": [{"key": "base_url", "value": "http://localhost:8000/api", "type": "default", "enabled": True}],
}

if __name__ == "__main__":
    (HERE / "quiz-night.postman_collection.json").write_text(json.dumps(collection, ensure_ascii=False, indent=2) + "\n")
    (HERE / "local.postman_environment.json").write_text(json.dumps(environment, indent=2) + "\n")
    count = sum(len(folder["item"]) for folder in collection["item"])
    print(f"{count} requests")
