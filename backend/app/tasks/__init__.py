from app.tasks.celery_app import celery_app
from app.tasks.report_tasks import (
    generate_report_async,
    process_scheduled_reports,
    send_report_email
)
from app.tasks.analytics_tasks import (
    aggregate_daily_analytics,
    calculate_kpis
)
from app.tasks.prediction_tasks import (
    calculate_patient_prediction,
    update_all_predictions
)
from app.tasks.export_tasks import (
    export_to_excel_async,
    export_to_csv_async,
    export_to_fhir_async,
    cleanup_expired_exports
)

__all__ = [
    "celery_app",
    "generate_report_async",
    "process_scheduled_reports",
    "send_report_email",
    "aggregate_daily_analytics",
    "calculate_kpis",
    "calculate_patient_prediction",
    "update_all_predictions",
    "export_to_excel_async",
    "export_to_csv_async",
    "export_to_fhir_async",
    "cleanup_expired_exports"
]
