# PR 05 · Масштабування WebSocket: два інстанси за nginx

**Гілка:** `feat/05-scaling` → `main`

## Що зроблено
- Профіль Compose `scaling`: `web1` + `web2` (Redis) + `nginx` з проксуванням WebSocket, round-robin без sticky sessions (D-38).
- Заголовок `X-Quiz-Instance` у відповідях і в рукостисканні WebSocket (`INSTANCE_NAME`).
- `scripts/prove_scaling.py`: проєктор і команда на різних інстансах, подія доходить через Redis.
- Ліміти за IP тепер спільні для всіх інстансів (Redis, Lua, «fail open») — закрито пункт аудиту A-11 (D-39).
- `docs/SCALING.md`: що де зберігається, sticky vs спільний стан, падіння інстансу, вузькі місця, як рахувати навантаження.

## Як перевірено
- Справжній nginx + два процеси uvicorn (Linux): `PROVEN` — відповідь на web2, проєктор на web1 показав `{'submitted': 1, 'total': 1}`.
- Ліміт входу через nginx: до виправлення 12 × 401 (ліміт подвоївся), після — 10 × 401 і 429.
- Тести `tests/ws/test_scaling.py`: спільний ліміт входу й нових WebSocket на двох інстансах, Redis-вікно, «fail open».
- Усього: `905 passed, 5 skipped`, покриття 97.0 %.

```powershell
docker compose --profile scaling up --build
python scripts\prove_scaling.py --api http://localhost:8080
```

## Ризики
- Docker-варіант профілю не запускався (у середовищі розробки немає Docker) — перевірено ту саму конфігурацію nginx з локальними адресами.
- Ліміт «2 з'єднання на команду» рахується в кожному інстансі окремо (описано в SCALING.md).

## Чекліст
- [x] Протокол не змінено
- [x] Тести зелені
