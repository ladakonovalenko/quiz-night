# PR audit/04 · Фронтенд

**Гілка:** `audit/04-frontend` → `main`

## Що зроблено
| ID | Виправлення | Тест |
|---|---|---|
| U-01 🟡 | QR-код (SVG) отримав `role="img"` і назву UA/EN | `src/components/JoinQr.test.tsx`; `e2e/a11y.spec.ts` (axe падав на `svg-img-alt` до виправлення) |
| — | Новий E2E-тест доступності: axe перевіряє WCAG 2.x A/AA на головній, вході, приєднанні, лобі ведучого, екрані й під час питання | `e2e/a11y.spec.ts` |
| U-02 🟡 | Маніфест PWA, іконки 192/512, maskable 512, apple-touch-icon, `theme-color` | `src/pwa.test.ts` (перевіряє розміри PNG) |
| U-04 🟡 | Поріг покриття у CI: lines 60, statements 59, branches 55, functions 51 % (трохи нижче поточного) | `npm run test:coverage` у CI |

## Що перевірено без змін
- `any`, `@ts-ignore`, `eslint-disable` — немає.
- `as` — лише на межах довіри: JSON від сервера, `localStorage` (U-03, план).
- Місць для XSS немає.
- `<html lang>` змінюється разом із мовою.
- У таймера є `role="timer"`, у лічильника — `aria-live`.

## Не зроблено (план)
- Service worker і офлайн-режим: для гри наживо офлайн мало що дає, а неправильний кеш шкодить оновленням.
- Тести для зон ведучого й екрана (покриття 28 % і 39 %).

## Чекліст
- [x] vitest 199, Playwright 6/6, typecheck, lint, build
