# PR 01 · Каркас Django

**Гілка:** `feat/01-django-skeleton` → `main`

## Що зроблено
- `backend_dj/`: проєкт `config` з налаштуваннями `base` / `dev` / `test` / `prod`; застосунки `accounts`, `quizzes`, `games`, `realtime`, `common`.
- Налаштування з `.env` через один типізований об'єкт `AppSettings` (ті самі змінні, що у FastAPI-версії) + нові `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `DJANGO_SETTINGS_MODULE`.
- ASGI-застосунок: Django для HTTP, Channels для WebSocket, обробка `lifespan`, `Runtime` у кожному scope (D-22).
- `GET /health` (DRF), Swagger на `/api/docs`, схема OpenAPI на `/api/schema`, Django Admin на `/admin/`.
- Docker: `backend_dj/Dockerfile` (без root, HEALTHCHECK), сервіс `web` у `docker-compose.yml` під профілем `django` (FastAPI `api` поки лишається за замовчуванням).
- pytest-django, ruff (lint + format), mypy з плагінами Django/DRF/pydantic, pre-commit.
- CI `Backend (Django)` на кожен push і PR: ruff, mypy, перевірка, що міграції актуальні, тести з покриттям ≥ 95 %.

## Чому
Рішення D-19 … D-23 у `docs/DECISIONS.md`.

## Як перевірити
```powershell
Set-Location C:\dev\quiz-night\backend_dj
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
ruff check .
mypy
pytest --cov
```
Очікувано: `12 passed`, покриття 99.5 %.

Запуск через Docker: `docker compose --profile django up web postgres redis`, потім `http://localhost:8000/health` і `http://localhost:8000/api/docs`.

## Ризики
- Сервіс `web` займає той самий порт 8000, що й `api`: запускай один із двох.
- Docker-образ і compose не запускались у середовищі розробки (немає Docker) — CI їх не будує.

## Після злиття на GitHub
Settings → Branches → Add rule для `main`: «Require a pull request before merging» і «Require status checks to pass» (Backend, Backend (Django), Frontend).

## Чекліст
- [x] Тести зелені: 12 passed, покриття 99.5 %
- [x] ruff, mypy чисті; `makemigrations --check` — змін немає
- [x] Секретів немає, лише `.env.example`
