from celery import Celery
from celery.schedules import crontab
from app.config import settings

celery_app = Celery(
    "maternakare",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.tasks.report_tasks",
        "app.tasks.analytics_tasks",
        "app.tasks.prediction_tasks",
        "app.tasks.export_tasks"
    ]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max
    task_soft_time_limit=3300,  # 55 minutes soft limit
    worker_prefetch_multiplier=1,
    result_expires=86400,  # Results expire after 24 hours
)

# Scheduled tasks (Celery Beat)
celery_app.conf.beat_schedule = {
    # Aggregate daily analytics every day at 1 AM
    "aggregate-daily-analytics": {
        "task": "app.tasks.analytics_tasks.aggregate_daily_analytics",
        "schedule": crontab(hour=1, minute=0),
    },
    # Run scheduled reports - check every 5 minutes
    "process-scheduled-reports": {
        "task": "app.tasks.report_tasks.process_scheduled_reports",
        "schedule": crontab(minute="*/5"),
    },
    # Update predictions for at-risk patients every 2 hours
    "update-predictions": {
        "task": "app.tasks.prediction_tasks.update_all_predictions",
        "schedule": crontab(minute=0, hour="*/2"),
    },
    # Cleanup old export files daily
    "cleanup-exports": {
        "task": "app.tasks.export_tasks.cleanup_expired_exports",
        "schedule": crontab(hour=3, minute=0),
    },
}
