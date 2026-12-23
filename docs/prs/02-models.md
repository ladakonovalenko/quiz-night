# PR 02 · Моделі, міграції й Django Admin

**Гілка:** `feat/02-models` → `main`

## Що зроблено
- Моделі `Host` (користувач Django), `Quiz`, `Round`, `Question`, `Game`, `Team`, `Answer` з **тими самими** назвами таблиць, колонок і обмежень, що у FastAPI-версії (D-24).
- Початкові міграції Django для `accounts`, `quizzes`, `games`.
- Паролі — звичайний bcrypt, як раніше (D-25); `on_delete` описано в D-26.
- Django Admin як редактор квізів: ведуча бачить лише свої квізи, раунди всередині квізу, питання всередині раунду, пошук і фільтри (D-27). Суперкористувач бачить усе.
- Команда `import_legacy`: копіює дані зі старої бази з тими самими id, відновлює послідовності, не друкує пароль з адреси (D-28).

## Як перевірити
```powershell
Set-Location C:\dev\quiz-night\backend_dj
pytest --cov
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Відкрий `http://localhost:8000/admin/`, створи квіз, раунд і питання.

Очікувано: `31 passed`, покриття 99.1 %.

## Ризики
- Каскадне видалення Django робить у Python, а не в базі. Ручний `DELETE FROM quizzes` у SQL тепер падає (D-26).
- Будь-який ведучий може зайти в адмінку і бачить там лише розділ квізів.

## Чекліст
- [x] Міграції `migrate games zero` → `migrate` проходять
- [x] Імпорт перевірено на справжній схемі старої версії
- [x] ruff, mypy, тести зелені
