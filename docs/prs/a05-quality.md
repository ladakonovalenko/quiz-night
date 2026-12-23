# PR audit/05 · Якість і dev-оточення

| ID | Що зроблено | Перевірка |
|---|---|---|
| Q-01 🟢 | Тест: усі міграції відкочуються до нуля й накочуються знову | `tests/test_migrations.py::test_every_migration_can_be_reversed_and_applied_again` (запобіжник; відкат працював і раніше — перевірено вручну під час аудиту) |
| Q-02 🟢 | pre-commit: ruff для `backend/`, `scripts/`, `loadtest/` з конфігом бекенду + oxlint фронтенду | `pre-commit run --all-files` — усе Passed |
| O-02 🟢 | Healthcheck `/ready` для сервісу `api` у dev-compose | YAML валідний; Docker тут недоступний |
