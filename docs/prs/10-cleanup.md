# PR 10 · Звірка паритету, видалення FastAPI, README

**Гілка:** `feat/10-cleanup` → `main`

## Що зроблено
- `docs/FEATURE_INVENTORY.md`: у кожного з 83 пунктів є колонка «Паритет» з тестами, що його доводять. Для W-10…W-30 колонку додано. Де покриття часткове, це сказано прямо (U-01, U-03, I-02, I-05).
- `backend/tests/test_inventory.py`: кожен згаданий тест існує; жоден пункт не лишився порожнім.
- Видалено FastAPI (`backend/`) і його CI. Код лишається в тезі `fastapi-final`.
- `backend_dj` → `backend`. Оновлено:
  - compose (Django + Celery за замовчуванням);
  - CI: `backend.yml` також лінтить `scripts/` і `loadtest/`;
  - pre-commit, Dockerfile, коментарі фронтенду;
  - `.env.example`: прибрано змінні FastAPI;
  - інструкцію для Render (`docs/deploy.md`).
- README англійською: Mermaid-архітектура, стек, запуск, тести, результати навантаження, протокол, деплой, структура.
- Старі навчальні записи позначені як історія (`docs/learning/README.md`).

## Як перевірено
- Backend: 959 passed, 5 skipped, покриття 97,2 %, ruff, mypy, міграції.
- Frontend: typecheck, lint, 196 тестів, build.
- Playwright: 5/5 з перейменованим `backend/` (Django + Celery worker).
- `test_code_rules`: усі коди помилок у README існують у коді.

## Ризики
- Хто має локальну копію зі старим `backend/` (FastAPI), отримає велику зміну. Але переходу даних не потрібно: схема та сама, `import_legacy` — для окремої старої бази.
- Workflow-файли ще ніде не запускались на GitHub.

## Чекліст
- [x] Кожен пункт інвентарю має тест або чесну примітку
- [x] Старий код доступний у тезі `fastapi-final`
- [x] Тести зелені
