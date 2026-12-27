# Quiz Night на чистому Windows: запуск з нуля

Ця інструкція — для компʼютера, де ще нічого не встановлено. Її можна пройти від
початку до кінця самостійно. Є два шляхи:

- **Шлях 1 (найпростіший):** усе працює в Docker, одна команда. Підходить, щоб
  запустити й зіграти.
- **Шлях 2 (для розробки):** бекенд і фронтенд запускаються на Windows напряму, з
  автоперезавантаженням при зміні коду. Postgres і Redis усе одно в Docker.

Позначка **[не перевірено на Windows]** означає, що крок перевірено лише в Linux
(той самий код, ті самі команди в PowerShell 7) або взято з документації, але не
запускалося на справжньому Windows. Повний список таких кроків — у кінці.

---

## 1. Що знадобиться

| Що | Вимога | Звідки |
|---|---|---|
| Windows | 64-bit: Windows 10 22H2 (збірка 19045) або Windows 11 23H2 (збірка 22631) і новіші | вимоги Docker Desktop |
| Редакція | Pro, Enterprise, Education названі офіційно. Home запускає лише Linux-контейнери, а нам інших і не треба, але на Home **[не перевірено]** | документація Docker |
| Памʼять | 8 ГБ RAM | вимоги Docker Desktop для WSL 2 |
| Процесор | 64-bit з SLAT, **віртуалізація ввімкнена в BIOS/UEFI** | вимоги Docker Desktop |
| Диск | орієнтовно 20 ГБ вільного (Docker Desktop, образи, `node_modules` ≈ 0,3 ГБ, `.venv` ≈ 0,35 ГБ, Chromium для тестів ≈ 1 ГБ) | оцінка, не офіційна цифра |
| Інтернет | так: завантаження інструментів, образів і пакетів | — |
| Права | адміністратор (для WSL, Docker Desktop і правила брандмауера) | — |
| Час | 30–60 хвилин уперше, з них багато — очікування завантажень | оцінка |

Перевірити версію Windows: натисни `Win + R`, введи `winver`, Enter.

Перевірити віртуалізацію: Диспетчер завдань (`Ctrl + Shift + Esc`) → Продуктивність →
ЦП → рядок «Віртуалізація: Увімкнено». Якщо «Вимкнено» — розділ 9, «Docker не стартує».

**Термінал.** Усі команди нижче — для PowerShell. Відкрий його: `Win + X` →
«Термінал» (або «Windows PowerShell»). Де потрібен адміністратор, сказано окремо:
`Win + X` → «Термінал (адміністратор)».

---

## 2. Встановлення інструментів

Найпростіше — через **winget** (менеджер програм Windows). Перевір, чи він є:

```powershell
winget --version
```

Якщо команди немає: встанови «App Installer» (Інсталятор програм) з Microsoft Store
або скористайся посиланнями «з сайту» нижче.

> Після кожного встановлення **закрий термінал і відкрий новий**: нові програми
> потрапляють у `PATH` лише в нових вікнах. Якщо команда «не знайдена» навіть у новому
> вікні — розділ 9.

### 2.1. Git

```powershell
winget install --id Git.Git --exact --source winget
```

З сайту: git-scm.com → Download for Windows; у майстрі все за замовчуванням.

Перевірка (у новому терміналі):

```powershell
git --version        # git version 2.x.x
```

### 2.2. Python 3.12

Проєкту потрібен саме **3.12**: так зібрано Docker-образи (`python:3.12-slim`), так
працює CI, і `pyproject.toml` вимагає `>=3.12`.

```powershell
winget install --id Python.Python.3.12 --exact --source winget
```

З сайту: python.org → Downloads → Windows → «Python 3.12.x» (Windows installer, 64-bit).
У першому вікні інсталятора **постав галочку «Add python.exe to PATH»**.

Перевірка:

```powershell
py -3.12 --version   # Python 3.12.x
```

`py` — це лаунчер Python, його ставить офіційний інсталятор. Скрипти проєкту шукають
Python саме через `py -3.12`. Якщо `python` відкриває Microsoft Store — розділ 9.

### 2.3. Node.js 22

Фронтенд вимагає Node **22.22.0 або новіший** (`frontend/package.json`, поле
`engines`); CI і Docker-образ працюють на Node 22.

```powershell
winget install --id OpenJS.NodeJS.22 --exact --source winget
```

З сайту: nodejs.org → завантаж інсталятор Node.js 22 (Windows Installer .msi).

Перевірка:

```powershell
node --version       # v22.22.0 або новіша
npm --version
```

Пакет `OpenJS.NodeJS.LTS` ставить новішу лінійку (24). Вона теж задовольняє
вимогу `>=22.22.0`, але CI перевіряє лише 22, тому рекомендовано саме 22.

### 2.4. WSL 2 і Docker Desktop

Docker Desktop на Windows запускає Linux-контейнери у WSL 2 (вбудований у Windows Linux).

**Крок 1. WSL.** Відкрий **термінал від імені адміністратора**:

```powershell
wsl --install
```

Перезавантаж компʼютер. Після перезавантаження, у звичайному терміналі:

```powershell
wsl --version        # «Версія WSL: 2.x.x»; потрібна 2.1.5 або новіша
wsl --update         # якщо версія старша
```

**Крок 2. Docker Desktop.**

```powershell
winget install --id Docker.DockerDesktop --exact --source winget
```

З сайту: docker.com → Products → Docker Desktop → Download for Windows. Під час
встановлення лиши вибраним «Use WSL 2».

**Крок 3. Перший запуск.** Перезавантаж компʼютер (інсталятор може попросити сам).
Відкрий Docker Desktop з меню «Пуск», прийми умови. Дочекайся внизу ліворуч
зеленого «Engine running». Вхід в акаунт Docker не обовʼязковий.

**Крок 4. Перевірка.**

```powershell
docker --version
docker compose version   # потрібна 2.24.0 або новіша
docker run hello-world   # має надрукувати «Hello from Docker!»
```

Проєкт використовує в `docker-compose.yml` синтаксис `env_file: required: false`, який
зʼявився в Docker Compose 2.24.0. Старіша версія видасть помилку про `env_file`.

### 2.5. За бажанням: VS Code і PowerShell 7

```powershell
winget install --id Microsoft.VisualStudioCode --exact --source winget
winget install --id Microsoft.PowerShell --exact --source winget
```

Скрипти проєкту працюють і у вбудованому Windows PowerShell 5.1, і в PowerShell 7 (`pwsh`).

### 2.6. Автоматична перевірка

Коли код уже є (розділ 3), скрипт покаже, чого бракує, нічого не змінюючи:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\bootstrap_windows.ps1 -CheckOnly
```

Приклад виводу (версії в тебе будуть свої):

```
== Інструменти
  [ok]    git      git version 2.43.0
  [ok]    python   Python 3.12.3
  [ok]    node     v22.23.5
  [ok]    wsl      встановлено
  [ok]    docker   Docker version 29.10.1, build c48360f
  [ok]    compose  5.8.1
```

Без `-CheckOnly` він ще й запропонує встановити відсутнє через winget (питає перед кожним).

---

## 3. Отримати код

Обери **один** спосіб.

### 3.1. З архіву `quiz-night.zip` (найпростіше)

Поклади архів у «Завантаження» і розпакуй у `C:\dev`:

```powershell
New-Item -ItemType Directory -Force C:\dev | Out-Null
Expand-Archive "$HOME\Downloads\quiz-night.zip" -DestinationPath C:\dev\quiz-night
Set-Location C:\dev\quiz-night
```

У zip немає історії git. Щоб працювати з гілками й комітами, використай спосіб 3.2.

> Шлях до папки краще без пробілів і кирилиці (`C:\dev\quiz-night`). Так менше
> сюрпризів з інструментами розробки.

### 3.2. З пакета `quiz-night.bundle` (уся історія і гілки)

Поклади `quiz-night.bundle` і `MAIN_HASH.txt` в одну папку (наприклад, «Завантаження»).
Скрипт `setup_local.ps1` лежить усередині репозиторію, тому спершу дістань його з
bundle, а потім запусти:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
New-Item -ItemType Directory -Force C:\dev | Out-Null
Set-Location C:\dev
git clone "$HOME\Downloads\quiz-night.bundle" quiz-night-tmp
.\quiz-night-tmp\scripts\setup_local.ps1 -Bundle "$HOME\Downloads\quiz-night.bundle" -Target C:\dev\quiz-night
Remove-Item -Recurse -Force .\quiz-night-tmp
Set-Location C:\dev\quiz-night
```

Що робить `setup_local.ps1`:
- перевіряє bundle і звіряє хеш `main` з `MAIN_HASH.txt` («main = … — збігається з очікуваним»);
- робить локальними всі гілки; тег `fastapi-final` приходить разом із клоном;
- створює `.env` з новими секретами;
- ставить усе для Шляху 2 і тестів: `.venv` з залежностями бекенду, `npm ci`, Chromium для Playwright, pre-commit.

Наявну папку `quiz-night` скрипт не видаляє, а перейменовує на `quiz-night-old-<дата>`.

### 3.3. З GitHub (коли репозиторій буде запушено)

```powershell
Set-Location C:\dev
git clone https://github.com/ladakonovalenko/quiz-night.git
Set-Location quiz-night
```

---

## 4. Налаштування `.env`

`.env` — файл з налаштуваннями й секретами для твого компʼютера. Він ніколи не
потрапляє в git. Створи його скриптом:

```powershell
py -3.12 scripts\make_env.py
```

```
.env created with new secrets (6 values set).
```

Що він робить:
- генерує випадкові `JWT_SECRET`, `DJANGO_SECRET_KEY` і пароль бази `POSTGRES_PASSWORD`
  (по 64 символи). Пароль одразу підставляється в `DATABASE_URL`;
- ставить значення для локального http: `ALLOWED_HOSTS=localhost,127.0.0.1`,
  `FRONTEND_ORIGIN=http://localhost:5173`, `COOKIE_SECURE=false`, `APP_ENV=dev`;
- **нічого секретного не друкує**.

Повторний запуск безпечний: наявні значення не змінюються, додаються лише нові ключі.
Пароль бази в наявному `.env` скрипт не чіпає ніколи, бо з ним уже створено базу.
`bootstrap_windows.ps1` і `setup_local.ps1` запускають `make_env.py` самі.

Для гри з телефонами (розділ 7): `py -3.12 scripts\make_env.py --lan-ip 192.168.1.23`.

---

## 5. Шлях 1: усе в Docker

### 5.1. Одним скриптом

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\bootstrap_windows.ps1
```

Скрипт по черзі:
1. перевіряє інструменти;
2. створює `.env`;
3. перевіряє, чи вільні порти 5432, 6379, 8000 і 5173. Якщо 5432 зайняв інший
   Postgres (наприклад, контейнер з курсу баз даних), пропонує зупинити його або
   запустити базу Quiz Night на іншому порту (5433…);
4. запускає `docker compose --profile web up -d --build`;
5. чекає, поки API відповість на `/ready`, а застосунок — на `http://localhost:5173`;
6. виконує міграції;
7. питає e-mail, імʼя і пароль ведучої (пароль приховано, двічі) і створює демо-квіз
   (2 раунди по 5 питань);
8. друкує адреси й «✅ Готово».

Перший запуск збирає образи й ставить залежності фронтенду: це 5–15 хвилин **(оцінка)**.
Наступні запуски — десятки секунд. Повторний запуск нічого не ламає. Якщо ведуча з
таким e-mail уже є, введи її пароль або додай `-NoSeed`.

### 5.2. Те саме вручну

```powershell
py -3.12 scripts\make_env.py
docker compose --profile web up -d --build
docker compose ps                                   # api, frontend — «healthy»
docker compose exec -T api python manage.py migrate --noinput
```

Що запущено: `postgres`, `redis`, `api` (Django, ASGI), `worker` (Celery), `beat`
(розклад Celery), `frontend` (застосунок, Vite). Профіль `web` додає саме `frontend`:
без нього `docker compose up` піднімає лише бекенд, як раніше.

**Ведуча і демо-квіз.** Скрипту `seed.py` потрібен пакет `httpx`. Пароль вводиться
приховано і передається через змінну цього вікна, тож не потрапляє в історію команд:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install httpx==0.29.0
$secure = Read-Host 'Пароль ведучої' -AsSecureString
$env:SEED_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR(
    [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
.\.venv\Scripts\python scripts\seed.py --email you@example.com --name "Ведуча"
Remove-Item Env:SEED_PASSWORD; Remove-Variable secure
```

```
Created «Демо-квіз: загальна ерудиція» (id 1): 2 rounds, 10 questions.
Log in at /host/login with you@example.com / (your password)
```

Без `SEED_PASSWORD` локальний `seed.py` створить демо-акаунт `demo@example.com` /
`demo-password-123`. Ще один варіант — зареєструватися просто в застосунку:
`http://localhost:5173/host/register`.

### 5.3. Адреси

| Адреса | Що там |
|---|---|
| http://localhost:5173/host | застосунок: ведуча (вхід, квізи, ігри) |
| http://localhost:5173/play | сторінка для команд |
| кнопка «Відкрити екран» у лобі гри | екран для проєктора |
| http://localhost:8000/admin/ | адмінка Django (вхід акаунтом ведучої) |
| http://localhost:8000/api/docs | документація API (Swagger) |
| http://localhost:8000/health | процес живий → `{"status":"ok",…}` |
| http://localhost:8000/ready | база і Redis відповідають → `{"status":"ready",…}` |

### 5.4. Логи, зупинка, очищення

```powershell
docker compose logs -f api                      # логи API (Ctrl+C — вийти)
docker compose --profile web logs -f frontend   # логи застосунку
docker compose --profile web stop               # зупинити (дані лишаються)
docker compose --profile web up -d              # запустити знову
docker compose --profile web down               # видалити контейнери (дані лишаються)
docker compose --profile web down --volumes     # ПОВНЕ очищення: база і node_modules зникнуть
```

Після повного очищення можна видалити й `.env`, і тоді `make_env.py` створить новий з
новими паролями. Якщо видалити лише `.env`, а базу лишити, новий пароль не підійде до
старої бази. `bootstrap_windows.ps1` це помітить і запитає, чи видаляти стару базу.

---

## 6. Шлях 2: розробка без Docker для бекенду

Бекенд і фронтенд працюють прямо на Windows і перезавантажуються при зміні коду.
Postgres і Redis — у Docker.

**1. Залежності.** Якщо ти використала `setup_local.ps1` (3.2), це вже зроблено. Інакше:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
Set-Location frontend; npm ci; Set-Location ..
```

**2. Postgres і Redis.** Якщо працює Шлях 1, спершу звільни порти 8000 і 5173:

```powershell
docker compose --profile web stop api worker beat frontend
docker compose up -d --wait postgres redis
```

**3. Фонові задачі.** Celery офіційно не підтримує Windows, тому найпростіше не
запускати воркер, а виконувати задачі в самому процесі API. Відкрий `.env` (наприклад,
`notepad .env`) і зміни рядок:

```
BACKGROUND_TASKS=inline
```

Так само працює безкоштовний Render: звіт після гри будується, а щогодинне прибирання
виконується без воркера (D-71).

**4. Бекенд** (термінал 1). Команди виконуються з папки `backend`: саме звідти Django
знаходить `..\.env`.

```powershell
Set-Location backend
..\.venv\Scripts\python manage.py migrate
..\.venv\Scripts\python -m uvicorn config.asgi:application --reload --port 8000
```

**5. Фронтенд** (термінал 2):

```powershell
Set-Location frontend
npm run dev            # http://localhost:5173; для телефонів: npm run dev:lan
```

**6. Ведуча й демо-квіз** — як у 5.2 (venv уже є).

Якщо хочеш справжній Celery-воркер: лиши `BACKGROUND_TASKS=celery` і в третьому
терміналі запусти з `backend` команду
`..\.venv\Scripts\celery -A config worker -Q quiz --pool=solo --loglevel=info`.
`--pool=solo` — режим в одному процесі, без форків **[не перевірено на Windows]**.

---

## 7. Зіграти тестову гру з телефонами

**1. Дізнайся IP ноутбука в Wi-Fi:**

```powershell
ipconfig
```

Шукай блок «Адаптер бездротової локальної мережі Wi-Fi» → «IPv4-адреса», наприклад
`192.168.1.23`. Адреси `172.x` (vEthernet, WSL) не підходять.

**2. Дозволь цю адресу в `.env` і перезапусти:**

```powershell
.\scripts\bootstrap_windows.ps1 -Lan          # визначить IP сам
# або вручну:
py -3.12 scripts\make_env.py --lan-ip 192.168.1.23
docker compose --profile web up -d --force-recreate api worker beat frontend
```

`ALLOWED_HOSTS` отримує IP, а `FRONTEND_ORIGIN` — `http://192.168.1.23:5173`. Без цього
сервер відхилить WebSocket телефона.

**3. Брандмауер Windows.** Телефони заходять на порт 5173. У **терміналі адміністратора**:

```powershell
Get-NetConnectionProfile                       # NetworkCategory має бути Private
Set-NetConnectionProfile -InterfaceAlias "Wi-Fi" -NetworkCategory Private   # якщо Public
New-NetFirewallRule -DisplayName "Quiz Night 5173" -Direction Inbound -Protocol TCP -LocalPort 5173 -Action Allow -Profile Private
```

Удома мережа має бути «Приватна». У публічних мережах (кавʼярня) порт краще не
відкривати. Прибрати правило: `Remove-NetFirewallRule -DisplayName "Quiz Night 5173"`.
**[не перевірено на Windows: чи потрібне правило, коли порт публікує Docker Desktop]**

**4. Гра:**
1. На ноутбуці відкрий **`http://192.168.1.23:5173/host`** (саме за IP, не `localhost`:
   QR-код у лобі веде на ту адресу, з якої відкрито сторінку). Увійди ведучою.
2. Створи гру з демо-квізу. У лобі натисни «Відкрити екран»: це вкладка для проєктора.
   Можна перетягнути її на другий монітор і натиснути F11.
3. Телефони в тій самій Wi-Fi сканують QR з екрана або відкривають
   `http://192.168.1.23:5173/play` і вводять код гри.
4. Почни гру, відповідай з телефонів, перевір відповіді, покажи правильну, фінал.

Якщо телефон не відкриває сторінку — розділ 9, «Телефон не бачить ноутбук».

---

## 8. Запуск тестів

### 8.1. Усе одразу

Потрібні `setup_local.ps1` (3.2) або залежності з розділу 6, і запущений Docker:

```powershell
.\scripts\verify_local.ps1               # ~10–20 хв (оцінка); наприкінці — зведення ✅/❌
.\scripts\verify_local.ps1 -SkipDocker   # без Docker: лише лінтери, юніт-тести, збірка
```

Він піднімає Postgres і Redis, проганяє ruff, mypy, pytest, lint, tsc, vitest, збірку,
`npm audit`. Далі, з Docker: смоук-гру в контейнерах, Playwright, збірки
production-образів і смоук-гру в образі для Render.

### 8.2. Окремо

```powershell
docker compose up -d --wait postgres redis

# бекенд (з папки backend)
Set-Location backend
$env:REQUIRE_REDIS = '1'
..\.venv\Scripts\python -m pytest -q          # ≈1 180 тестів
..\.venv\Scripts\python -m ruff check . ; ..\.venv\Scripts\python -m mypy
Remove-Item Env:REQUIRE_REDIS
Set-Location ..

# фронтенд (з папки frontend)
Set-Location frontend
npm test                                       # vitest
npm run test:coverage
npx playwright install chromium                # один раз: браузер для E2E
npm run e2e                                    # потрібні API на :8000 і воркер (або inline)
Set-Location ..
```

Для `npm run e2e` бекенд має працювати (Шлях 1 або 2). Фронтенд Playwright запускає сам.

---

## 9. Типові проблеми

**«Виконання сценаріїв вимкнено в цій системі» / «running scripts is disabled».**
Дозволь скрипти лише в цьому вікні (нічого не змінює назавжди):
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

**Команда «не знайдена» після встановлення.** Закрий **усі** вікна терміналу й відкрий
нове. Не допомогло — перевір шлях: `$env:Path -split ';'`. Python має бути в
`...\AppData\Local\Programs\Python\Python312\`, Node — у `C:\Program Files\nodejs\`.
Перевстанови з галочкою «Add to PATH».

**`python` відкриває Microsoft Store.** Це заглушка Windows. Використовуй `py -3.12`
або вимкни її: Параметри → Програми → Додаткові параметри програм → Псевдоніми
виконання програм → вимкни `python.exe` і `python3.exe`.

**Docker не стартує / «WSL 2 installation is incomplete» / «Virtualization not enabled».**
1. Віртуалізація: перезавантаж компʼютер, зайди в BIOS/UEFI (зазвичай F2, Del або F10
   під час старту) і ввімкни Intel VT-x / AMD-V (SVM). Назва залежить від виробника.
2. WSL: у терміналі адміністратора `wsl --install`, потім `wsl --update`, перезавантаження.
3. Перезапусти Docker Desktop: значок у треї → Quit, потім знову відкрий.

**Порт зайнятий («port is already allocated», «address already in use»).** Знайди, хто його тримає:

```powershell
Get-NetTCPConnection -LocalPort 5432 -State Listen | Select-Object LocalPort, OwningProcess
Get-Process -Id <OwningProcess>
```

Якщо там `com.docker.backend` або `wslrelay`, порт тримає Docker-контейнер. Подивись який:
`docker ps --filter "publish=5432" --format "{{.Names}}"`, і зупини його: `docker stop <імʼя>`.
Дані контейнера лишаються, а `docker start <імʼя>` запустить його знову.

Часто це встановлений раніше Postgres або база з навчального курсу (5432), інший
`npm run dev` (5173) або контейнери Шляху 1, коли запускаєш Шлях 2.

Якщо інший Postgres має працювати одночасно з Quiz Night, перенеси базу Quiz Night на
інший порт: `py -3.12 scripts\make_env.py --postgres-port 5433`. Скрипт змінить
`POSTGRES_PORT` і `DATABASE_URL` разом. `bootstrap_windows.ps1` пропонує це сам.

**`\r`, «bad interpreter», `start.sh: not found` у контейнері.** Файли зберегли з
віндовими кінцями рядків (CRLF). Репозиторій сам тримає LF (`.gitattributes`:
`eol=lf`), тож це трапляється, лише якщо файли редагували поза git або копіювали
архівом через інший інструмент. Рекомендовано
`git config --global core.autocrlf false`. Відновити файл: `git checkout -- <файл>`.
У VS Code: внизу праворуч «CRLF» → «LF».

**Антивірус блокує або все дуже повільно.** Antivirus перевіряє тисячі файлів у
`node_modules` і `.venv`. Додай `C:\dev\quiz-night` у винятки Microsoft Defender:
Безпека Windows → Захист від вірусів і загроз → Керування параметрами → Виключення.
Лише для своєї папки з кодом.

**Повільний перший запуск.** Нормально: завантажуються образи Postgres, Redis, Node і
Python, збираються образи, ставиться `npm ci`. Стежити: `docker compose --profile web logs -f`.
Наступні запуски швидкі. `npm ci` повторюється лише при зміні `package-lock.json`.

**Не вдається увійти ведучою (CSRF / cookie) через http.** Локально cookie йдуть
звичайним http лише з `COOKIE_SECURE=false` (так пише `make_env.py`). Перевір `.env`,
потім `docker compose --profile web up -d --force-recreate api`. Телефонам команд
cookie не потрібні: вони заходять кодом гри.

**Телефон не бачить ноутбук.** По черзі:
- телефон у тій самій Wi-Fi, а не в мобільному інтернеті;
- адреса саме `http://` (не https) і з портом `:5173`;
- IP є в `.env` (розділ 7.2), і контейнери перезапущено;
- правило брандмауера і мережа «Приватна» (7.3);
- гостьова Wi-Fi часто ізолює пристрої одне від одного: використай основну мережу
  або точку доступу з телефона.

**«Environment is not ready for production: …» і список змінних.** Це перевірка для
продакшну: вона вмикається, коли `APP_ENV=prod`. Локально в `.env` має бути
`APP_ENV=dev`. Для деплою кожен рядок списку каже, яку змінну задати (`docs/deploy.md`).

**`Error 401 … invalid_credentials` від `seed.py`.** Ведуча з цим e-mail уже існує з
іншим паролем. Введи її пароль, інший e-mail або пропусти (`-NoSeed`).

**Емодзі або кирилиця у виводі скриптів — «знаки питання» чи `UnicodeEncodeError`.**
Скрипти проєкту вмикають UTF-8 для Python самі (`PYTHONUTF8=1`). Якщо запускаєш
`seed.py` або інший Python-скрипт напряму і бачиш таку помилку, виконай у цьому вікні
`$env:PYTHONUTF8 = '1'`.

**API не стає `healthy` / `/ready` відповідає 503.** Подивись `docker compose logs api`.
Якщо там `password authentication failed`, база створена з іншим паролем, ніж у
`.env`: або поверни старий `.env`, або видали базу (`docker compose --profile web down --volumes`).

---

## 10. Шпаргалка

| Що | Команда |
|---|---|
| Дозволити скрипти у вікні | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| Усе з нуля одним скриптом | `.\scripts\bootstrap_windows.ps1` (`-Lan` для телефонів) |
| Запустити | `docker compose --profile web up -d` |
| Зупинити | `docker compose --profile web stop` |
| Що працює | `docker compose ps` |
| Логи API | `docker compose logs -f api` |
| Міграції | `docker compose exec -T api python manage.py migrate` |
| Ведуча + демо-квіз | `.\.venv\Scripts\python scripts\seed.py --email you@example.com` (пароль — 5.2) |
| Усі тести | `.\scripts\verify_local.ps1` |
| Оновити код (git) | `git pull`, потім `docker compose --profile web up -d --build` |

---

## Перевірити мені на справжньому Windows

**Перевірено на справжньому Windows** (27.12.2026: Windows PowerShell 5.1, Docker 29.7.2,
Compose 5.5.0, Python 3.12.10, Node 24.18): `bootstrap_windows.ps1 -CheckOnly`; `py -3.12` знаходиться; WSL
визначається; Шлях 1 повністю — збірка образів, усі контейнери `healthy`, міграції,
ведуча й демо-квіз. Тоді ж знайдено й виправлено три проблеми:
- порт 5432 зайнятий контейнером з іншого курсу → перевірка портів і `--postgres-port`;
- перший запуск бази: перевірка стану казала «healthy» ще під час ініціалізації, і API
  не міг підʼєднатися → перевірка стану через мережу (`pg_isready -h 127.0.0.1`);
- `seed.py` створював ведучу, а потім падав на друку кирилиці (cp1252) → UTF-8 для
  Python у скриптах.

**Перевірено в Linux-середовищі** (PowerShell 7.4, Python 3.12, Node 22, ті самі
скрипти): свіжий клон з bundle через `setup_local.ps1`; `make_env.py`; Шлях 2 повністю
(міграції, uvicorn, `npm run dev`, демо-квіз, смоук-гра через проксі Vite, зокрема з
Origin адреси в мережі); увесь набір тестів бекенду з `.env` від `make_env.py`; 11 E2E
Playwright; `verify_local.ps1 -SkipDocker`; гілки `bootstrap_windows.ps1` із замінником
`docker` (зайнятий порт: зупинити контейнер або інший порт; кирилиця при cp1252).

**Ще не перевірено:**
1. встановлення через `winget` з нуля (у тебе все вже було встановлено);
2. `wsl --install` і перше встановлення Docker Desktop;
3. автоматичне визначення IP Wi-Fi (`-Lan`), правило брандмауера і гра з телефона;
4. Шлях 2 на Windows і Celery-воркер з `--pool=solo`;
5. `verify_local.ps1` з Docker на Windows;
6. Windows Home.

Якщо щось із цього не спрацює, надішли вивід команди: виправлю.

## Джерела

- Docker Desktop: вимоги для Windows і WSL 2 — docs.docker.com/desktop/setup/install/windows-install/
- Docker Compose: `env_file` з `required` з версії 2.24.0 — docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/
- winget: `Python.Python.3.12`, `OpenJS.NodeJS.22` — winstall.app, wingetly.io
