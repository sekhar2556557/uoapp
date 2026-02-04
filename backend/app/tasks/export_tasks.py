import os
from datetime import datetime, timedelta
from celery import shared_task
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

engine = create_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


@shared_task(bind=True, max_retries=3)
def export_to_excel_async(self, export_job_id: str, data_config: dict):
    """Export data to Excel format asynchronously."""
    from app.models import ExportJob
    from app.services.export_service import generate_excel_export
    
    db = SessionLocal()
    try:
        job = db.query(ExportJob).filter(ExportJob.id == export_job_id).first()
        if not job:
            return {"error": "Export job not found"}
        
        job.status = "processing"
        job.started_at = datetime.utcnow()
        db.commit()
        
        result = generate_excel_export(db, data_config)
        
        job.status = "completed"
        job.file_path = result["file_path"]
        job.file_size = result.get("file_size")
        job.row_count = str(result.get("row_count", 0))
        job.completed_at = datetime.utcnow()
        job.expires_at = datetime.utcnow() + timedelta(hours=24)
        db.commit()
        
        return {"status": "completed", "file_path": result["file_path"]}
        
    except Exception as e:
        if job:
            job.status = "failed"
            job.error_message = str(e)[:500]
            job.completed_at = datetime.utcnow()
            db.commit()
        self.retry(exc=e, countdown=60)
    finally:
        db.close()


@shared_task(bind=True, max_retries=3)
def export_to_csv_async(self, export_job_id: str, data_config: dict):
    """Export data to CSV format asynchronously."""
    from app.models import ExportJob
    from app.services.export_service import generate_csv_export
    
    db = SessionLocal()
    try:
        job = db.query(ExportJob).filter(ExportJob.id == export_job_id).first()
        if not job:
            return {"error": "Export job not found"}
        
        job.status = "processing"
        job.started_at = datetime.utcnow()
        db.commit()
        
        result = generate_csv_export(db, data_config)
        
        job.status = "completed"
        job.file_path = result["file_path"]
        job.file_size = result.get("file_size")
        job.row_count = str(result.get("row_count", 0))
        job.completed_at = datetime.utcnow()
        job.expires_at = datetime.utcnow() + timedelta(hours=24)
        db.commit()
        
        return {"status": "completed", "file_path": result["file_path"]}
        
    except Exception as e:
        if job:
            job.status = "failed"
            job.error_message = str(e)[:500]
            job.completed_at = datetime.utcnow()
            db.commit()
        self.retry(exc=e, countdown=60)
    finally:
        db.close()


@shared_task(bind=True, max_retries=3)
def export_to_fhir_async(self, export_job_id: str, data_config: dict):
    """Export data to FHIR format asynchronously."""
    from app.models import ExportJob
    from app.services.fhir_converter import generate_fhir_bundle
    
    db = SessionLocal()
    try:
        job = db.query(ExportJob).filter(ExportJob.id == export_job_id).first()
        if not job:
            return {"error": "Export job not found"}
        
        job.status = "processing"
        job.started_at = datetime.utcnow()
        db.commit()
        
        result = generate_fhir_bundle(db, data_config)
        
        job.status = "completed"
        job.file_path = result["file_path"]
        job.file_size = result.get("file_size")
        job.row_count = str(result.get("resource_count", 0))
        job.completed_at = datetime.utcnow()
        job.expires_at = datetime.utcnow() + timedelta(hours=24)
        db.commit()
        
        return {"status": "completed", "file_path": result["file_path"]}
        
    except Exception as e:
        if job:
            job.status = "failed"
            job.error_message = str(e)[:500]
            job.completed_at = datetime.utcnow()
            db.commit()
        self.retry(exc=e, countdown=60)
    finally:
        db.close()


@shared_task
def cleanup_expired_exports():
    """Clean up expired export files."""
    from app.models import ExportJob
    
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        
        expired_jobs = db.query(ExportJob).filter(
            ExportJob.expires_at < now,
            ExportJob.file_path.isnot(None)
        ).all()
        
        deleted_count = 0
        for job in expired_jobs:
            if job.file_path and os.path.exists(job.file_path):
                try:
                    os.remove(job.file_path)
                    deleted_count += 1
                except OSError:
                    pass
            
            db.delete(job)
        
        db.commit()
        
        return {"deleted_files": deleted_count}
        
    finally:
        db.close()
