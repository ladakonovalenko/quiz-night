# PR audit/01 · Безпека

**Гілка:** `audit/01-security` → `main`

## Що виправлено
| ID | Що було | Що стало | Тест |
|---|---|---|---|
| S-02 🟠 | Назва команди `=HYPERLINK(...)` потрапляла в CSV як формула | клітинки, що починаються з `= + - @`, табуляції чи `\r`, отримують `'` спереду | `test_tasks.py::test_report_cells_cannot_become_spreadsheet_formulas` |
| S-01 🟠 | `/admin/login/` без обмеження спроб, обхід ліміту 10/хв | спроби входу в адмінку рахуються в тому ж вікні, що й `/auth/login`; шлях задається через `ADMIN_URL` | `tests/ws/test_admin_limits.py` (memory і Redis) |
| S-03 🟠 | nginx писав у лог повні URL з токенами, включно з JWT ведучого | власний `log_format quiz_safe` без query string, з `request_id` | `test_deploy_files.py::test_nginx_never_logs_query_strings` + перевірка на живому nginx |
| S-04 🟡 | `check --deploy`: немає HSTS і редиректу на HTTPS | `SECURE_HSTS_SECONDS`, `SECURE_SSL_REDIRECT` (крім `/health`, `/ready`, `/metrics`); preload — рішення власника, вимкнено | `test_settings.py::test_prod_settings_pass_djangos_deploy_check` |
| S-05 🟡 | `/metrics` публічний там, де немає nginx (Render) | без `METRICS_TOKEN` відповідає лише прямим запитам із приватної мережі | `test_observability.py::test_metrics_without_a_token_only_answer_the_private_network` |
| S-06 🟡 | прод стартував з `ALLOWED_HOSTS='*'`, локальною базою й CORS | прод вимагає явних `ALLOWED_HOSTS`, `DATABASE_URL`, `FRONTEND_ORIGIN` (і `REDIS_URL` у режимі Redis) | `test_settings.py::test_prod_needs_its_addresses_set_explicitly` |

Кожен тест спершу падав на старому коді, потім проходив.

## Як перевірити
```powershell
Set-Location backend; pytest tests/ws/test_admin_limits.py tests/test_settings.py tests/test_tasks.py tests/test_deploy_files.py tests/test_observability.py
```

## Ризики
- Render: потрібні змінні `ALLOWED_HOSTS`, `FRONTEND_ORIGIN`, `DATABASE_URL`, `REDIS_URL` — без них сервер не стартує (так і задумано; інструкція оновлена).
- Якщо health check Render надсилає інший `Host`, ніж адреса сервісу, Django відповість 400 — перевірити при першому деплої.
- `SSL_REDIRECT=true` потребує `X-Forwarded-Proto: https` від проксі (Render і наш nginx його надсилають).

## Чекліст
- [x] Тест спершу падає, потім проходить
- [x] Повний прогін: 971 passed, 5 skipped, покриття 97 %
