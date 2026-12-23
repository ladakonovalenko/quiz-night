# Аудит Quiz Night простими словами

Цей посібник пояснює, що показав аудит після переходу з FastAPI на Django: як його робили, що знайшли, що виправили і що лишилося. Таблиця всіх знахідок — у `docs/AUDIT_REPORT.md`. Тут пояснення: чому це важливо і як воно працює.

Аналогія на весь документ: **аудит — це техогляд машини після заміни двигуна.** Двигун (FastAPI) замінили на інший (Django). Машина їде, але це ще не означає, що гальма, фари й ремені працюють як раніше. Техогляд не вірить продавцю на слово: він сам вмикає кожну фару.

---

## 1. Як робити аудит коду

### Головне правило: перевіряй, а не читай

Документація каже, як мало бути. Код каже, як написано. Лише **запуск** каже, як воно працює насправді. Тому кожна знахідка в цьому аудиті має «як відтворити»: команду, тест або сценарій, який будь-хто може повторити.

```mermaid
flowchart LR
    A[Читаю код і документи] --> B[Гіпотеза: тут може бути проблема]
    B --> C[Відтворюю: тест, скрипт, запуск]
    C -->|не відтворилось| D[Записую в 'перевірено — проблем немає']
    C -->|відтворилось| E[Знахідка: ID, критичність, як відтворити]
    E --> F[Тест, що падає]
    F --> G[Виправлення]
    G --> H[Тест зелений + усі інші зелені]
    H --> I[Гілка audit/NN, PR-опис, злиття в main]
```

### Порядок: спершу аудит, потім виправлення

Як лікар: спершу всі аналізи, потім лікування. Якщо лікувати по одному симптому, можна витратити день на дрібницю, поки поруч лежить серйозна проблема. Тому спочатку повна таблиця знахідок, потім виправлення за критичністю: 🔴 → 🟠 → 🟡.

### Як оцінювати критичність

| Рівень | Питання | Приклад з аудиту |
|---|---|---|
| 🔴 critical | Чужа людина може зламати чи вкрасти прямо зараз, без особливих умов? | не знайдено |
| 🟠 high | Реальна шкода за реалістичних умов? | S-02: назва команди стає формулою в Excel ведучого |
| 🟡 medium | Шкода за збігу обставин або в конкретному середовищі? | S-05: `/metrics` відкритий на Render |
| 🟢 low | Незручність, борг, «добре б мати»? | S-07: JWT без відкликання |

### Чекліст

**Паритет (якщо щось переписували)**
- [ ] Стару версію запущено поруч, однаковий сценарій пройдено на обох
- [ ] Порівняно статус-коди, тексти помилок, заголовки, коди закриття WebSocket
- [ ] Кожна відмінність або виправлена, або записана як свідома (⚠️ з причиною)

**Конкурентність**
- [ ] Кожне «перевір, потім запиши» захищене (унікальний індекс, `select_for_update`, лок)
- [ ] Гонки відтворено на двох живих інстансах, а не лише в юніт-тестах
- [ ] Ресурси (групи, підписки, таймери) звільняються і при помилці

**Безпека**
- [ ] `manage.py check --deploy` без попереджень
- [ ] Ліміти на всі входи з паролем (включно з адмінкою!)
- [ ] Секрети не потрапляють у логи (застосунку і проксі)
- [ ] Дані користувача, що йдуть у файли (CSV), не стають кодом
- [ ] pip-audit, npm audit, bandit, gitleaks

**Продуктивність**
- [ ] Кількість SQL не росте з кількістю записів (N+1)
- [ ] Навантажувальний тест повторено, цифри відтворюються

**Відмовостійкість**
- [ ] Вимкнути Redis і Postgres посеред гри: що бачить користувач? Що після відновлення?

**Фронтенд**
- [ ] axe у браузері, TS strict, тексти в i18n, PWA

**Якість**
- [ ] Пороги покриття в CI, однакові лінтери локально й у CI, міграції відкочуються

---

## 2. Паритет: що змінилось після переходу

### Як перевіряли

Стара версія запущена з тегу `fastapi-final` в окремій папці (`git worktree`), нова — з `main`. Обидві отримали **однаковий сценарій із 256 кроків** (`scripts/contract_check.py`): реєстрація, помилки валідації, квізи, гра, десять кодів закриття WebSocket, помилки протоколу, пізня команда, друга вкладка ведучого.

Аналогія: **два перекладачі перекладають той самий текст**, а ми порівнюємо результати рядок за рядком. Імена, токени й час різні щоразу, тому скрипт спершу замінює їх на мітки (`<token>`, `<id1>`), а потім порівнює.

```mermaid
sequenceDiagram
    participant S as contract_check.py
    participant O as Стара (FastAPI, :8100)
    participant N as Нова (Django, :8200)
    S->>O: крок 1..256
    O-->>S: відповідь
    S->>N: той самий крок
    N-->>S: відповідь
    S->>S: нормалізую (id, токени, час) і порівнюю
    S->>S: звіт: однакові / різні кроки
```

### Результат

- **WebSocket: 123 кроки ідентичні** у режимах memory і Redis. Протокол гри не змінився.
- **REST:** статус-коди збігаються, крім preflight CORS.
- **Рушій гри** (групування, нечіткий збіг, бали) — той самий код, змінено лише імпорти.
- **Інвентар:** 82 ✅ · 9 ⚠️ · 0 ❌ (`docs/FEATURE_INVENTORY.md`).

### Що було втрачено або змінено — і виправлено

| ID | Що сталося | Чому | Що зроблено |
|---|---|---|---|
| P-01 | Частина помилок API стала українською | Django перекладає свої повідомлення під `LANGUAGE_CODE="uk"` | API знову англійською, адмінка українською (D-56) |
| P-04 | `Authorization: Basic …` → `invalid_token` замість `not_authenticated` | simplejwt інакше розбирає заголовок | Заголовок розбираємо самі |
| P-08 | `/docs` та `/openapi.json` переїхали, `/redoc` зник | drf-spectacular має інші адреси | 301 зі старих адрес |
| P-09 | `scripts/` випали з mypy у CI | Новий workflow | Повернуто |
| P-10 | Залишки FastAPI: `email-validator`, псевдонім `FastAPI` у тесті | Хвости переносу | Прибрано |

### Що відрізняється свідомо (⚠️)

- Тексти валідації (коди й поля ті самі; клієнт показує свій текст за кодом).
- DRF додає заголовок `Allow`.
- `?limit=&offset=` дає сторінку `{count, next, results}` (без параметрів — як раніше, D-33).
- 404 у dev — HTML-сторінка Django (у проді JSON).
- Preflight CORS з чужого сайту: було 400, стало 200 без дозволу — браузер однаково блокує.

---

## 3. Гонки

**Гонка** — це коли дві дії відбуваються «одночасно», і результат залежить від того, хто встиг першим. Аналогія: **двоє бронюють останнє місце в літаку з двох телефонів.** Обидва бачать «вільно», обидва тиснуть «купити». Без захисту продадуть два квитки на одне місце.

Небезпечний шаблон завжди однаковий: **«перевір → запиши»**. Між перевіркою і записом хтось інший встигає зробити те саме.

Усі гонки нижче відтворено на **двох живих інстансах** зі спільними Redis і Postgres, по 3 прогони (`/home/claude/audit/race_probe.py`, поза репо). Захист у всіх був ще з FastAPI-версії і правильно перенесений. Нова гонка — лише одна (C-01).

### A. Один email реєструють 10 разів одночасно

```mermaid
sequenceDiagram
    participant T1 as Запит 1 (інстанс A)
    participant T2 as Запит 2 (інстанс B)
    participant DB as Postgres
    T1->>DB: INSERT user email=x
    T2->>DB: INSERT user email=x
    DB-->>T1: OK
    DB-->>T2: IntegrityError (унікальний індекс)
    T2-->>T2: 409 email_taken
```

**Захист:** унікальний індекс на email + перехоплення `IntegrityError` → 409. Перевірка «чи є такий email» у коді — лише для гарного повідомлення; справжній охоронець — база. **Результат:** 1 × 201, 9 × 409.

### B. 60 команд приєднуються одночасно (максимум 50)

```mermaid
sequenceDiagram
    participant J1 as Join 1
    participant J2 as Join 2
    participant DB as Postgres
    J1->>DB: SELECT game ... FOR UPDATE
    Note over DB: рядок гри заблоковано
    J2->>DB: SELECT game ... FOR UPDATE (чекає)
    J1->>DB: COUNT teams = 49 → INSERT → COMMIT
    DB-->>J2: тепер твоя черга
    J2->>DB: COUNT teams = 50 → 409 game_full
```

**Захист:** `select_for_update()` на рядку гри — це «одна каса»: приєднання стають у чергу. Без цього 60 запитів одночасно побачили б «49 команд» і всі записались. **Результат:** рівно 50 у базі.

### C. 10 команд з однаковою назвою

**Захист:** той самий лок гри + унікальний індекс `(game, name_key)`, де `name_key` — нормалізована назва (без регістру, невидимих символів і схожих літер). **Результат:** 1 × 201.

### D. Дві вкладки ведучого одночасно тиснуть «старт» / «далі»

```mermaid
sequenceDiagram
    participant H1 as Вкладка 1 (A)
    participant H2 as Вкладка 2 (B)
    participant L as Redis-лок гри
    participant S as Стан гри (Redis)
    H1->>L: SET lock NX
    H2->>L: SET lock NX (чекає)
    H1->>S: version 7 → питання 1, version 8
    H1->>L: звільнити
    H2->>L: отримав лок
    H2->>S: стан уже "question" → invalid_transition
```

**Захист:** спільний для всіх інстансів лок у Redis (`SET key token NX PX ttl`) і машина станів: «старт» дозволений лише з лобі. **Результат:** одне питання, друга вкладка отримує `invalid_transition`.

### E. Одна команда, дві вкладки, відповідають одночасно

**Захист:** лок гри + унікальний індекс `(game, question, team)` у таблиці відповідей: повторна відповідь оновлює рядок, а не додає новий. **Результат:** один рядок, обидві вкладки бачать фінальну відповідь.

### F. Таймер закриває питання, а команда саме відповідає

```mermaid
sequenceDiagram
    participant T as Таймер (будь-який інстанс)
    participant C as Команда
    participant R as Redis
    T->>R: SET timeout:q NX (хто закриває?)
    R-->>T: OK — я
    C->>R: лок гри
    T->>R: лок гри (чекає)
    C->>R: відповідь прийнята (питання ще відкрите)
    T->>R: закриваю питання
    Note over C,T: або навпаки: тоді команда отримує time_is_up
```

**Захист:** лише один таймер «застовпує» закриття (`SET … NX`), а сам перехід — під локом гри. Відповідь і закриття не можуть перемішатись. **Результат:** вердикт клієнта завжди збігається з базою.

### G. Дві вкладки оцінюють ту саму групу відповідей

**Захист:** лок гри + оцінка — це «встановити бали», а не «додати бали». Двічі встановити 1 бал = 1 бал. **Результат:** бали не подвоюються.

### H. Нова гонка: сокет «застрягав» у групі (C-01, 🟡, виправлено)

Канал Channels додається до групи гри **до** snapshot — щоб не пропустити подій між snapshot і підпискою. Але якщо `hub.connect` падав (наприклад, клієнт пішов посеред відправки snapshot), сокет лишався в групі назавжди.

```mermaid
sequenceDiagram
    participant WS as Consumer
    participant G as Група гри
    participant H as Hub
    WS->>G: group_add
    WS->>H: connect → snapshot
    H--xWS: виняток (клієнт пішов)
    Note over G: БУЛО: канал лишається в групі —<br/>кожна подія гри йде «в нікуди»
    WS->>G: СТАЛО: group_discard у except BaseException, потім raise
```

Аналогія: гість пішов із вечірки, але його ім'я лишилось у списку розсилки — йому вічно надсилають запрошення. **Тест:** `tests/ws/test_group_cleanup.py` (спершу падав: у групі 1 канал після закриття).

### Помилка в навантажувальному тесті, а не в сервері

Під час повторних прогонів Locust частина команд на двох інстансах «губила» перше питання. Перевірка показала: сервер приймає WebSocket (`accept`) **до** перевірки токена й snapshot (щоб закрити сокет своїм кодом). Locust вважав команду готовою вже після рукостискання, і ведучий стартував гру, поки частина команд ще чекала snapshot. Сервер поводився правильно: такі команди отримували snapshot із поточним питанням. Виправлено сам Locust: команда «готова» лише після snapshot. Окремий скрипт перевірив і серверну гіпотезу (подія, опублікована на іншому інстансі одразу після snapshot): 0 пропущених із 400.

---

## 4. Безпека

Відповідність OWASP Top 10 (2021):

| ID | Знахідка | OWASP | Крит. | Виправлення |
|---|---|---|---|---|
| S-01 | Вхід в адмінку без ліміту — обхід ліміту `/auth/login` 10/хв | A07 Identification & Authentication Failures | 🟠 | Адмінка рахується в тому ж вікні, що й `/auth/login`, спільно через Redis; шлях `ADMIN_URL` |
| S-02 | CSV/formula injection: назва команди `=HYPERLINK(...)` стає формулою | A03 Injection | 🟠 | Комірки, що починаються з `= + - @`, табуляції чи `\r`, отримують `'` (D-60) |
| S-03 | nginx писав у лог повні токени з URL WebSocket, включно з JWT ведучого | A09 Security Logging & Monitoring Failures | 🟠 | Формат `quiz_safe`: метод і шлях без query string |
| S-04 | Немає HSTS і редиректу на HTTPS у Django (на Render — взагалі) | A05 Security Misconfiguration | 🟡 | HSTS, `SSL_REDIRECT`; тест `check --deploy --fail-level WARNING` |
| S-05 | `/metrics` публічний на Render | A01 Broken Access Control | 🟡 | Без токена — лише напряму з приватної мережі |
| S-06 | Прод стартував з `ALLOWED_HOSTS='*'`, базою `localhost`, CORS `localhost` | A05 Security Misconfiguration | 🟡 | У проді ці змінні обов'язкові (D-57) |
| S-07 | JWT 12 год без відкликання | A07 | 🟢 | План |
| S-08 | Токени в `localStorage` | A07 / A03 (через XSS) | 🟢 | План; місць для XSS не знайдено, CSP суворий |
| S-10 | Пароль ≥ 8 без перевірки на поширені | A07 | 🟢 | План |

### Пояснення найважливішого

**S-02, formula injection.** CSV — це просто текст. Але Excel, побачивши в комірці `=HYPERLINK("http://зло","Клікни")`, виконує її як формулу. Команда сама вибирає собі назву, тобто **чужа людина пише вміст файлу, який відкриє ведучий.** Аналогія: хтось підкинув у вашу пошту не лист, а наклейку «натисни тут», яка виглядає як частина бланка. Апостроф на початку каже Excel: «це текст».

**S-03, токени в логах.** Браузер не може передати заголовок `Authorization` у WebSocket, тому токен їде в URL (`?token=…`). URL пишуть у логи всі проксі. Лог — це файл, який читає більше людей (і програм), ніж мають знати пароль ведучого. Тепер nginx пише `$uri` (шлях без параметрів).

**S-01, адмінка.** Кожен ведучий має `is_staff=True` (редагує квізи в адмінці), тож форма входу адмінки — це **другі двері до того самого замка, без охоронця.** Тест: 11-та спроба за хвилину → 429.

### Перевірено — чисто

pip-audit і npm audit — 0 вразливостей; gitleaks по всій історії — 0 секретів; bandit — лише хибні спрацювання; `innerHTML`/`dangerouslySetInnerHTML`/`eval` — немає; IDOR (чужий квіз чи гра за id) — 404; WebSocket з чужого Origin — закривається; у логах застосунку токени — лише `***`.

---

## 5. Продуктивність

### N+1

**N+1** — це коли на список із N елементів робиться 1 запит за списком і ще N запитів «по одному». Аналогія: принести з магазину 10 товарів, ходячи 10 разів, замість одного разу з кошиком.

Перевірка: кількість SQL на 5 ендпоінтів при 3 і при 6 квізах. **Стала: 2–4 запити** незалежно від кількості — `select_related`/`prefetch_related` працюють. Індекси: `games.code` (з тестом EXPLAIN), унікальні індекси з розділу 3 водночас є і швидкими індексами пошуку.

### Розмір повідомлень WebSocket

Найбільше повідомлення — `snapshot` і `review_ready` (усі групи відповідей). N-02 (🟢, план): `review_ready` після кожної оцінки надсилає всі групи заново, хоча змінилась одна. Для 50 команд це кілобайти — не проблема зараз, але перше місце для оптимізації (надсилати лише змінену групу).

### Locust: до і після

Аналогія: **навантажувальний тест — це репетиція вечора з 300 командами, коли всі натискають «відправити» за дві секунди до кінця.** Ми не питаємо «чи працює», ми питаємо «де ламається першим».

Усе працює на одній машині з 2 ядрами (nginx, інстанси, Postgres, Redis і сам Locust), тож цифри відносні.

| Команд | Інстансів | Прийнято (до аудиту → повтор) | Підтвердження p95 (до → повтор) |
|---|---|---|---|
| 30 | 1 | 450/450 → 450/450 | 270–300 мс → 340–390 мс |
| 30 | 2 | 450/450 → 450/450 | 270–360 мс → 430–440 мс |
| 150 | 1 | 450/450 → **423/450** | 1,5 с → 2,2 с |
| 150 | 2 | 450/450 → 450/450 | 0,78 с → 1,2 с |
| 300 | 1 | 656/900 → 592/900 | 2,5 с → 2,5 с |
| 300 | 2 | 900/900 → **889/900** | 1,8 с → 2,1 с |

**Чесний висновок:** форма результатів відтворилась (один зал — з запасом; другий інстанс допомагає від 150 команд; 300 на одному — межа), а точні мілісекунди — ні: повтор на 20–50 % повільніший. Причину не встановлено: одна спільна VM, по одному прогону на великі сценарії, і між прогонами змінились код і сам тест. Тому в README тепер нові цифри і примітка, що стабільна саме різниця «1 vs 2 інстанси».

**Шторм перепідключень** (новий сценарій `--storm-question`): усі команди посеред питання одночасно рвуть з'єднання і підключаються знову — як після збою Wi-Fi у залі.

| Команд | Інстансів | Перепідключились | p95 до нового snapshot |
|---|---|---|---|
| 150 | 1 | 150/150 | 0,81 с |
| 150 | 2 | 150/150 | 0,39 с |
| 300 | 1 | 300/300 | 1,7 с |
| 300 | 2 | 300/300 | 1,3 с |

Жодного невдалого перепідключення. Повні таблиці й сирі CSV-цифри: `docs/LOAD_TEST.md`.

---

## 6. Відмовостійкість

Перевірено вручну: зупинка сервісу посеред питання, потім запуск.

```mermaid
flowchart TD
    R[Redis впав] --> R1["/ready → 503 (балансувальник прибирає інстанс)"]
    R --> R2[Команда, що відповідає → помилка, клієнт повторює]
    R --> R3["Новий WebSocket → HTTP 500 на рукостисканні (R-03, прийнято)"]
    R --> R4["Приєднання → БУЛО 500 без токена (R-01)<br/>СТАЛО 201 з токеном"]
    R --> R5[Після відновлення: гра продовжується, snapshot правильний]
    P[Postgres впав] --> P1["Команди чекають до 10 с (тайм-аут пулу), потім помилка (R-02, план)"]
    P --> P2[Після відновлення: гра продовжується]
    W[Celery-воркер впав] --> W1[Звіти й прибирання стоять у черзі Redis]
    W --> W2[Після запуску виконуються; задачі ідемпотентні — подвійний запуск безпечний]
```

### R-01 (🟠, виправлено): приєднання, поки Redis лежить

**Було:** команда записувалась у Postgres, але повідомити живу гру (Redis) не вдавалось → клієнт отримував 500 **без токена**. Повторна спроба: «назва зайнята» (бо в базі вона вже є). Після відновлення Redis команди не було в живому стані (`unknown_team`). Команда «застрягала» назавжди.

Аналогія: вас записали в журнал готелю, але ключ не видали, а другий раз записати не можуть — «ви вже є».

**Стало (D-59):**
1. Join відповідає 201 з токеном, навіть якщо повідомити гру не вдалось (warning у лог).
2. Коли команда підключається, а її немає в живому стані, хаб перечитує стан із Postgres — там є всі команди й відповіді.

**Тест:** `tests/ws/test_outages.py` (memory і Redis).

---

## 7. Фронтенд

| Що | Результат |
|---|---|
| TypeScript strict | так, без `any` у коді застосунку |
| a11y (axe, WCAG 2.1 AA, 8 сторінок у браузері) | **було:** `svg-img-alt` (serious) — QR-код без назви (U-01). **Стало:** 0 порушень |
| i18n | UA/EN; новий текст для QR додано в обидві мови |
| PWA | **було:** лише `favicon.svg`. **Стало:** маніфест, іконки 192/512/maskable, `theme-color` (U-02). Service worker — план |
| Покриття | 61 % рядків, тепер **поріг у CI** (U-04). Зони ведучого (28 %) і екрана (39 %) — найслабші |
| Типи з сервера | U-03 (🟢, план): дані з сервера й `localStorage` приводяться до типів без перевірки |

**Чому QR-код — серйозно для a11y.** Скрінрідер, дійшовши до SVG без назви, мовчить або читає «зображення». Незрячий ведучий не знає, що на екрані QR для команд. `role="img"` + `title` — і читач каже «QR-код: відкриває сторінку приєднання».

**U-03 простими словами.** TypeScript перевіряє типи лише під час збірки. Коли приходить JSON із сервера, `as Snapshot` — це **обіцянка**, а не перевірка. Якщо сервер змінить формат, помилка вилізе глибоко в UI. Ліки — схема (zod) на межі: перевірити один раз при отриманні.

---

## 8. Тести і якість

| Що | Стан |
|---|---|
| Бекенд | pytest: 986 тестів, покриття 97 %, поріг 95 % у CI |
| Фронтенд | vitest 199 тестів, поріг покриття тепер у CI |
| E2E | Playwright: повна гра + a11y (6 сценаріїв), 5 прогонів поспіль зелені |
| Типи | mypy strict для бекенду **і `scripts/`** (P-09) |
| Лінтери | ruff / oxlint однакові локально, у pre-commit (тепер і фронтенд, Q-02) і в CI |
| Міграції | `makemigrations --check` у CI; **новий тест:** усі міграції відкочуються до нуля і накатуються знову (Q-01) |
| Контракт зі старою версією | `scripts/contract_check.py` (ручний запуск, потребує обох версій) |

**Правило «тест, що спершу падає».** Кожне виправлення поведінки починалось із тесту, який відтворює проблему і **падає**. Лише потім код. Так ми знаємо, що тест справді перевіряє проблему, а не проходить «завжди». Приклад, де це врятувало: тест для QR-коду пройшов одразу — бо ключ i18n ще не існував і `title` був `undefined`, а перевірка шукала `undefined`. Без «спершу падає» це був би фальшивий зелений тест.

---

## 9. Що лишилось — по черзі

1. **O-01 (🟡, твоя дія):** зібрати Docker-образи й запустити `docker compose up` dev і prod — тут Docker немає; переконатися, що CI `ops.yml` зелений після push.
2. **Render:** додати нові змінні (`ALLOWED_HOSTS`, `FRONTEND_ORIGIN`, `DATABASE_URL`, `REDIS_URL` тепер обов'язкові; за бажанням `ADMIN_URL`) і перевірити, що health check проходить з `ALLOWED_HOSTS` (не перевірено тут).
3. **U-04 далі:** тести для зон ведучого й екрана (28 % і 39 %).
4. **U-03:** zod-схеми на межі сервер → клієнт.
5. **S-07:** коротший access-токен + refresh із відкликанням.
6. **S-10:** перевірка пароля на поширені (`CommonPasswordValidator` Django).
7. **N-02:** `review_ready` — лише змінена група.
8. **R-02:** коротший тайм-аут пулу для WebSocket-команд, щоб помилка приходила за 2–3 с, а не 10.
9. **S-08:** токени з `localStorage` у httpOnly cookie (потребує CSRF-захисту і зміни WS-автентифікації).
10. **PWA:** service worker для офлайн-оболонки.

---

## 10. Підготовка до співбесіди

### Пітч на 1 хвилину (англійською)

> Quiz Night is a real-time pub-quiz app: a host runs the game from a laptop, teams answer from their phones, and a projector shows the questions and the leaderboard. I first built it with FastAPI and then migrated it to Django, DRF, Channels and Celery, with React and TypeScript on the front end. After the migration I audited it the way a reviewer would: I ran the old and new versions side by side with a 256-step contract script, reproduced race conditions on two live instances sharing Redis and Postgres, ran security scanners and Django's deploy check, killed Redis and Postgres in the middle of a question, and re-ran the load tests. I found about twenty issues worth fixing, including CSV formula injection, tokens in proxy logs and an unthrottled admin login, and fixed every high-severity one, and every medium one that didn't need infrastructure I didn't have, each behaviour fix with a test that failed first. The project has about a thousand backend tests at 97 % coverage, Playwright end-to-end and accessibility tests, and it scales horizontally behind nginx.

### 15 питань і короткі відповіді

1. **How did you make sure the migration didn't break anything?** — I ran both versions side by side and replayed the same 256-step scenario against each, normalizing ids, tokens and timestamps, then diffed the results. The WebSocket protocol was identical in all 123 steps; every REST difference was either fixed or documented.

2. **What's a race condition you protected against?** — Joining a game with a 50-team limit. Sixty simultaneous joins would all see 49 teams. I lock the game row with `select_for_update`, so joins queue up, and exactly 50 get in.

3. **Why not just check in code whether the email exists?** — Because two requests can both check, both see "free", and both insert. The unique index in the database is the real guard; the code check is only for a nicer error.

4. **How do multiple server instances coordinate?** — Game state lives in Redis, guarded by a per-game lock (`SET NX PX`). Events go through Redis pub/sub, so a team on instance B sees what the host did on instance A. Only one instance claims each question's timer.

5. **What is CSV injection?** — If user-controlled text starting with `=` goes into a CSV, Excel runs it as a formula. Team names are user-controlled, so I prefix such cells with an apostrophe, as OWASP recommends.

6. **Why were tokens in the logs, and why does that matter?** — Browsers can't set headers on WebSockets, so the token goes in the URL, and proxies log URLs. Logs are read by more people and tools than should hold the host's JWT. Nginx now logs the path without the query string.

7. **What happens if Redis goes down mid-game?** — The readiness probe fails so the load balancer stops routing there; commands fail and clients retry; once Redis is back the game continues from its state. One bug: a join during the outage left the team without a token — now it gets the token and the live state is rebuilt from Postgres on connect.

8. **How do you avoid N+1 queries?** — `select_related` and `prefetch_related`, and a check that counts SQL queries at two dataset sizes: the count must stay constant. It was 2–4 queries for every endpoint.

9. **How do you call the ORM from async code in Channels?** — Django raises `SynchronousOnlyOperation` if you try; all database work goes through `sync_to_async` in a thin adapter, and the game engine itself is pure, with no I/O.

10. **What did the load test show?** — On one 2-vCPU VM, 30 teams answering in the same second get every answer acknowledged within ~0.4 s at p95; at 300 teams one instance rejects a third of the answers as too late, two instances accept 889 of 900. When I re-ran it during the audit, the picture held but the milliseconds were 20–50 % worse, so I report the 1-vs-2 difference as the reliable part, not the absolute numbers.

11. **What's the difference between `/health` and `/ready`?** — `/health` says the process is alive; `/ready` also checks Postgres and Redis. Restarting a process because Redis is down wouldn't help, but stopping traffic to it would.

12. **How do you handle reconnects?** — The client reconnects with backoff and receives a full snapshot; the server joins the broadcast group before building the snapshot, and events are versioned, so nothing is missed or applied twice.

13. **Why write the test before the fix?** — To prove the test actually detects the bug. One of my tests passed before the fix because of an undefined translation key; that's how I caught a test that would always be green.

14. **What would you improve next?** — Runtime validation of server data on the client, refresh tokens with revocation, and more front-end tests for the host and projector screens.

15. **What did you learn from the audit?** — Not to trust documentation, including my own: the inventory missed behaviour the framework changed silently, like translated error messages and different doc URLs. Only running both versions found it.
