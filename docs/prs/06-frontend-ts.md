# PR 06 · Фронтенд: типи з OpenAPI і Redux Toolkit

**Гілка:** `feat/06-frontend-ts` → `main`

## Що зроблено
- Фронтенд уже був на TypeScript зі `strict` і `noUncheckedIndexedAccess`, без `any` — перевірено пошуком і `tsc`.
- Типи REST тепер генеруються зі схеми бекенду: `docs/openapi.yaml` → `npm run api:types` → `src/api/generated.ts`; `src/api/types.ts` лише дає їм звичні назви (D-40).
- Схема OpenAPI стала точною: окремі компоненти запитів і відповідей, усі поля відповіді обов'язкові, `token_type` і `status` — enum.
- CI: тест бекенду падає, якщо схема застаріла; CI фронтенду перегенеровує типи й падає на різниці.
- Стан гри — у Redux Toolkit: `gameSlice` (три дії й селектор), окремий store на кожну відкриту гру (D-41).
- i18n UA/EN і дизайн «Неон і лев» не змінювались.

## Як перевірено
- `typecheck`, `lint`, 189 тестів vitest (+3 тести store), збірка.
- Повна гра в Chromium через UI проти Django-бекенду (Redis): ведучий, проєктор, телефон, 5 команд-ботів, офлайн-черга, два питання, подіум — без помилок, лог сервера чистий.

```powershell
Set-Location C:\dev\quiz-night\frontend
npm ci
npm run api:types
npm run typecheck
npm test
```

## Ризики
- Бандл виріс з 427 до 454 КБ (gzip 131 → 141 КБ) через Redux Toolkit і react-redux.
- `npm run api:types` качає openapi-typescript через `npx`, бо той ще не підтримує TypeScript 7 як залежність.

## Чекліст
- [x] Усі три маршрути (`/host`, `/play`, `/screen`) перевірені з новим бекендом
- [x] Тести й збірка зелені
