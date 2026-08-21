from __future__ import annotations

from celery import Celery

from .settings import get_settings

settings = get_settings()
celery_app = Celery("globalnews", broker=settings.redis_url, backend=settings.redis_url, include=["app.tasks"])
celery_app.conf.update(
    task_default_queue="maintenance",
    task_routes={
        "app.tasks.fetch_task": {"queue": "fetch"},
        "app.tasks.process_task": {"queue": "process"},
        "app.tasks.analyze_task": {"queue": "analyze"},
        "app.tasks.publish_task": {"queue": "publish"},
    },
    beat_schedule={
        "daily-local-brief": {"task": "app.tasks.publish_task", "schedule": 3600.0},
        "source-fetch": {"task": "app.tasks.fetch_task", "schedule": 1800.0},
    },
    timezone="UTC",
)
