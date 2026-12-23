# Навчальні записи етапів (версія FastAPI)

Документи `00`–`10` писались під час створення першої версії на FastAPI. Вони збережені як історія рішень. Код тієї версії — у тезі `fastapi-final`:

```powershell
git switch --detach fastapi-final   # подивитись старий код
git switch main                     # повернутись
```

Що з них досі актуально: рушій гри (`03`), протокол WebSocket (`04`), фронтенд (`05`), дизайн (`10`). Ці частини перенесені без змін.

Актуальний посібник по всьому проєкту — [`../LEARNING_GUIDE.md`](../LEARNING_GUIDE.md).

| Старий шлях | Новий шлях |
|---|---|
| `backend/app/engine/` | `backend/games/engine/` |
| `backend/app/realtime/` | `backend/realtime/` |
| `backend/app/api/`, `services/` | `backend/*/views.py`, `services.py` (DRF) |
| `backend/app/models/`, `alembic/` | `backend/*/models.py`, `*/migrations/` |
| `backend/app/config.py`, `limits.py`, `security.py` | `backend/common/` |
