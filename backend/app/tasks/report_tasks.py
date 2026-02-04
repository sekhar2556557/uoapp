from datetime import datetime, timedelta
from celery import shared_task
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from croniter import croniter

from app.config import settings
from app.services.report_generator import generate_report_file
from app.services.email_service import send_email_with_attachment

engine = create_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


@shared_task(bind=True, max_retries=3)
def generate_report_async(self, report_run_id: str, template_config: dict, parameters: dict, export_format: str):
    """Generate a report asynchronously."""
    from app.models import ReportRun
    
    db = SessionLocal()
    try:
        report_run = db.query(ReportRun).filter(ReportRun.id == report_run_id).first()
        if not report_run:
            return {"error": "Report run not found"}
        
        report_run.status = "processing"
        report_run.started_at = datetime.utcnow()
        db.commit()
        
        # Generate the report
        result = generate_report_file(
            db=db,
            template_config=template_config,
            parameters=parameters,
            export_format=export_format
        )
        
        report_run.status = "completed"
        report_run.file_path = result["file_path"]
        report_run.file_format = export_format
        report_run.file_size = result.get("file_size")
        report_run.row_count = str(result.get("row_count", 0))
        report_run.completed_at = datetime.utcnow()
        db.commit()
        
        return {"status": "completed", "file_path": result["file_path"]}
        
    except Exception as e:
        if report_run:
            report_run.status = "failed"
            report_run.error_message = str(e)
            report_run.completed_at = datetime.utcnow()
            db.commit()
        
        self.retry(exc=e, countdown=60)
    finally:
        db.close()


@shared_task
def process_scheduled_reports():
    """Process all scheduled reports that are due."""
    from app.models import ScheduledReport, ReportRun
    
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        
        # Find reports that are due
        scheduled_reports = db.query(ScheduledReport).filter(
            ScheduledReport.is_active == True,
            ScheduledReport.next_run_at <= now
        ).all()
        
        for scheduled in scheduled_reports:
            # Create report run
            report_run = ReportRun(
                scheduled_report_id=scheduled.id,
                template_id=scheduled.template_id,
                user_id=scheduled.user_id,
                status="pending",
                file_format=scheduled.export_format,
                parameters=scheduled.parameters
            )
            db.add(report_run)
            db.commit()
            
            # Trigger async generation
            generate_report_async.delay(
                str(report_run.id),
                scheduled.template.template_config,
                scheduled.parameters,
                scheduled.export_format
            )
            
            # Update next run time
            cron = croniter(scheduled.schedule_cron, now)
            scheduled.last_run_at = now
            scheduled.next_run_at = cron.get_next(datetime)
            db.commit()
            
            # Send email when complete (chain task)
            if scheduled.recipients:
                send_report_email.delay(
                    str(report_run.id),
                    scheduled.recipients,
                    scheduled.name
                )
        
        return {"processed": len(scheduled_reports)}
        
    finally:
        db.close()


@shared_task(bind=True, max_retries=3)
def send_report_email(self, report_run_id: str, recipients: list, report_name: str):
    """Send report via email after generation completes."""
    from app.models import ReportRun
    import time
    
    db = SessionLocal()
    try:
        # Wait for report to complete (poll for up to 5 minutes)
        for _ in range(60):
            report_run = db.query(ReportRun).filter(ReportRun.id == report_run_id).first()
            if report_run and report_run.status == "completed":
                break
            elif report_run and report_run.status == "failed":
                return {"error": "Report generation failed"}
            time.sleep(5)
            db.refresh(report_run) if report_run else None
        
        if not report_run or report_run.status != "completed":
            return {"error": "Report not ready"}
        
        # Send email
        send_email_with_attachment(
            to_emails=recipients,
            subject=f"MaternaKARE Report: {report_name}",
            body=f"Your scheduled report '{report_name}' is attached.",
            attachment_path=report_run.file_path,
            attachment_name=f"{report_name}.{report_run.file_format}"
        )
        
        return {"sent_to": recipients}
        
    except Exception as e:
        self.retry(exc=e, countdown=120)
    finally:
        db.close()
