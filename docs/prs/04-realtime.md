# PR 04 · Ігровий рушій і Django Channels

**Гілка:** `feat/04-realtime` → `main`

## Що зроблено
- `GameConsumer` для `/ws/games/{code}`: ті самі перевірки, коди закриття й повідомлення, що у FastAPI-версії (D-35).
- `GameHub` перенесено майже рядок у рядок; доступ до БД — Django ORM у робочих потоках (`realtime/db.py`, `persistence.py`, `state_loader.py`).
- Група Channels на кожну гру; кожен consumer пропускає лише свої повідомлення і ті, що новіші за його snapshot.
- channels-redis (pub/sub) як channel layer; у режимі `memory` — in-memory layer (D-36).
- Виправлено: `answers.submitted_at` бере час із годинника рушія (міграція `games 0002`).

## Як перевірено
- Увесь набір WebSocket-тестів FastAPI-версії (113) проходить без змін перевірок, у режимах memory і Redis, зокрема два «інстанси» в одному тесті, рестарт, втрата даних Redis, змагання двох вкладок (D-37).
- Нові тести через `WebsocketCommunicator`: ролі, перепідключення, код 4401.
- Наживо: 15/15 протокольних перевірок аудиту на двох процесах uvicorn зі спільним Redis, включно з падінням одного сервера посеред питання.

```powershell
Set-Location C:\dev\quiz-night\backend_dj
$env:REQUIRE_REDIS = "1"
pytest --cov
```
Очікувано: `901 passed, 5 skipped`, покриття 97.2 %.

Гра наживо:
```powershell
docker compose --profile django up web postgres redis
```
Фронтенд без змін: `npm run dev` у `frontend`.

## Ризики
- Ліміт з'єднань (4409) рахується в кожному інстансі окремо — як і раніше.
- Якщо Redis недоступний, сервер не стартує (так і має бути: `Redis is not reachable`).

## Чекліст
- [x] Протокол WebSocket не змінено
- [x] Старі тести зелені на новому бекенді
- [x] ruff, mypy, тести зелені
