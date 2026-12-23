# Деплой на власний сервер (VPS)

> Підготовлено, але **не розгорнуто**: потрібні твій сервер, домен і акаунти. Усі домени тут — заглушки (`example.com`). Справжні значення живуть лише в `.env` на сервері, у git їх немає.

```mermaid
flowchart LR
    U[Браузери: ведучий, телефони, проєктор] -- 443 HTTPS / WSS --> N[nginx<br/>фронтенд + проксі]
    N -- round-robin --> W1[web #1<br/>uvicorn]
    N --> W2[web #2<br/>uvicorn]
    W1 & W2 --> P[(Postgres)]
    W1 & W2 <--> R[(Redis<br/>стан ігор, pub/sub, черга)]
    R --> C[Celery worker]
    B[Celery beat] --> R
    C --> P
    CB[certbot] -. сертифікати .-> N
```

Назовні відкриті лише порти nginx: 80 і 443. Postgres і Redis доступні тільки всередині мережі Docker.

## Що потрібно від тебе

| Що | Де взяти |
|---|---|
| VPS з Ubuntu 22.04/24.04, ≥ 2 ГБ RAM | Hetzner, DigitalOcean, Contabo тощо |
| SSH-ключ | `ssh-keygen -t ed25519` (крок 1) |
| Домен і два записи DNS A на IP сервера | `quiz.example.com` (фронтенд) і `api.quiz.example.com` (API) |
| Email для Let's Encrypt | будь-який твій |
| (за бажанням) Sentry DSN | sentry.io → проєкт → Client Keys |

## 1. SSH-ключ (Windows, PowerShell)

```powershell
ssh-keygen -t ed25519 -C "quiz-night"
Get-Content $env:USERPROFILE\.ssh\id_ed25519.pub   # цей рядок встав у панелі хостера при створенні сервера
```

## 2. Підготовка сервера (один раз, від root)

```powershell
scp deploy\setup_server.sh root@SERVER_IP:/root/
ssh root@SERVER_IP "bash /root/setup_server.sh"
```

Скрипт:
- оновлює систему й вмикає автоматичні оновлення безпеки;
- створює користувача `quiz` (вхід лише за ключем) і вимикає вхід root і паролі, але тільки якщо ключ на місці;
- налаштовує фаєрвол: відкриті 22, 80, 443;
- ставить Docker і fail2ban.

**Не закривай вікно root**, поки в новому вікні не спрацює `ssh quiz@SERVER_IP`.

## 3. Код і налаштування (від `quiz`)

```bash
ssh quiz@SERVER_IP
git clone https://github.com/<you>/quiz-night.git /opt/quiz-night
cd /opt/quiz-night
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # тричі: JWT_SECRET, DJANGO_SECRET_KEY, POSTGRES_PASSWORD
nano .env
```

У `.env` заповни:
- `APP_DOMAIN`, `API_DOMAIN`, `LETSENCRYPT_EMAIL`;
- `JWT_SECRET`, `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD`;
- за бажанням `SENTRY_DSN`.

Решту лиши як є. `.env` не потрапляє в git.

## 4. HTTPS-сертифікат (один раз)

```bash
STAGING=1 bash deploy/init_letsencrypt.sh   # спершу тестовий (ліміти Let's Encrypt не витрачаються)
bash deploy/init_letsencrypt.sh             # потім справжній
```

Далі сертифікат оновлює сервіс `certbot` (двічі на добу), а nginx перечитує його кожні 6 годин.

## 5. Деплой (кожне оновлення)

```bash
cd /opt/quiz-night && bash deploy/deploy.sh          # остання версія main
bash deploy/deploy.sh v1.0.0                         # або тег / коміт
```

Що відбувається:
1. Код потрібної версії, образи з тегом коміту.
2. Бекап бази в `backups/` (останні 14).
3. Міграції — **один раз**, до старту нової версії.
4. `collectstatic` для адмінки.
5. Старт: 2 × web, worker, beat, nginx.
6. Очікування `https://API_DOMAIN/ready` (Postgres і Redis відповідають). Не дочекались за 90 с — показ логів і повернення попередньої версії.

## 6. Перевірка й щоденні команди

```bash
curl https://api.quiz.example.com/ready                            # {"status":"ready",...}
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f --tail=100 web   # JSON-рядки з request_id і game_code
docker compose -f docker-compose.prod.yml logs --tail=50 nginx     # шляхи без query string: токенів у лозі немає
docker compose -f docker-compose.prod.yml exec web python manage.py createsuperuser   # вхід в /admin/
```

Перший акаунт ведучого реєструється через сайт. Суперкористувач потрібен лише для `/admin/`.

## Відновлення з бекапу

```bash
gunzip -c backups/quiz-YYYYMMDD-HHMMSS-<commit>.sql.gz | \
  docker compose -f docker-compose.prod.yml exec -T postgres sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'
```

Бекапи лежать на тому ж сервері. Для справжньої надійності копіюй їх деінде, наприклад `scp` на свій комп'ютер або в об'єктне сховище.

## Пам'ятка з ресурсів

`DB_POOL_SIZE=10` × 2 web + worker + beat ≈ 25 з'єднань з Postgres (ліміт 100). Redis обмежено 256 МБ. Логи кожного контейнера ротуються: 5 × 10 МБ.
