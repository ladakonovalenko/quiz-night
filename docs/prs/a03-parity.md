# PR audit/03 · Паритет з FastAPI

**Гілка:** `audit/03-parity` → `main`

## Що зроблено
- **Контрактний прогін** `scripts/contract_check.py`. Обидві версії запускаються поруч, стара — з тегу `fastapi-final` в окремому git worktree. Скрипт проганяє той самий сценарій, 256 кроків: REST, коди закриття WebSocket, повна гра, помилки протоколу, ліміти. Потім нормалізує id, токени й час і показує розбіжності.
- Результат до виправлень: WebSocket ідентичний у режимах memory і Redis, статус-коди REST збігаються. Розходилися мова повідомлень, схеми `Authorization`, адреси документації та дрібниці.

| ID | Виправлення | Тест |
|---|---|---|
| P-01 🟡 | API відповідає англійською (middleware `ApiInEnglishMiddleware`), адмінка лишається українською | `test_validation.py::test_api_messages_are_english_like_the_fastapi_version`, `::test_the_admin_stays_ukrainian` |
| P-04 🟢 | `Basic …` або `Bearer` без токена → `not_authenticated`, як раніше | `test_auth.py::test_another_scheme_or_no_token_counts_as_missing` |
| P-08 🟢 | `/docs`, `/redoc`, `/openapi.json` → 301 на нові адреси | `test_health.py::test_old_api_doc_urls_lead_to_the_new_ones` |
| P-09 🟢 | CI знову перевіряє типи в `scripts/` | workflow |
| P-10 🟢 | прибрано `email-validator`; псевдонім `FastAPI` у тесті; чесний опис `QuizApp.state` | — |

- `docs/FEATURE_INVENTORY.md`: статус для кожного з 83 пунктів і 8 нових (X-01…X-08) — 82 ✅, 9 ⚠️, 0 ❌. `test_inventory.py` вимагає статус у кожному рядку й падає на ❌.

## Після виправлень
Контрактний прогін: лишились розбіжності, які прийнято свідомо, кожна описана в інвентарі (X-03…X-06, A-01, A-02, A-15).

## Як перевірити
```powershell
git worktree add ..\qn-old fastapi-final       # стара версія поруч
# запусти стару на :8100, нову на :8200 (свіжі бази, STATE_STORE=memory, REST_AUTH_PER_MINUTE=1000)
python scripts/contract_check.py --old http://localhost:8100 --new http://localhost:8200
```

## Чекліст
- [x] 985 passed, 5 skipped, покриття 97 %
- [x] Кожне виправлення має тест, що спершу падав
