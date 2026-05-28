from celery import Celery
from celery.schedules import crontab

from config import settings

# Создаем Celery приложение
celery_app = Celery(
    "dating_tasks",
    broker=settings.CELERY_BROKER_URL or "redis://localhost:6379/1",
    backend=settings.CELERY_RESULT_BACKEND or "redis://localhost:6379/1",
    include=["tasks.matches", "tasks.ai"],
)

# Настройки Celery
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 минут
    task_soft_time_limit=15 * 60,  # 15 минут
)

# Периодические задачи
celery_app.conf.beat_schedule = {
    # Протухание мэтчей каждый день в 3:00
    "expire-old-matches": {
        "task": "tasks.matches.expire_old_matches_task",
        "schedule": crontab(hour=3, minute=0),
        "options": {"queue": "periodic"},
    },
    # Очистка старых уведомлений раз в неделю
    # 'clean-old-notifications': {
    #     'task': 'tasks.notifications.clean_old_notifications',
    #     'schedule': crontab(day_of_week='sunday', hour=4, minute=0),
    #     'options': {'queue': 'periodic'}
    # },
}
