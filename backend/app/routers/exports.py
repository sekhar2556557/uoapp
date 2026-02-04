from fastapi import APIRouter, Depends, HTTPException, Query, status, BackgroundTasks
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import date, datetime, timedelta
from uuid import UUID
from pydantic import BaseModel, Field
import os
import io

from app.database import get_db
from app.models.user import User
from app.models.prediction import ExportJob
from app.utils.deps import get_current_user
from app.services.audit_service import get_audit_service
from app.services.export_service import generate_excel_export, generate_csv_export
from app.services.fhir_converter import generate_fhir_bundle, get_fhir_patient, get_fhir_observations
from app.config import settings

router = APIRouter(prefix="/api/exports", tags=["Data Exports"])


# Request/Response Schemas
class ExportRequest(BaseModel):
    export_type: str = Field(..., description="Type of data: measurements, alerts, fluid_balance")
    format: str = Field(default="excel", description="Export format: excel, csv, fhir")
    patient_id: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    filters: Optional[dict] = None


class AsyncExportRequest(BaseModel):
    export_type: str
    format: str = "excel"
    patient_id: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    filters: Optional[dict] = None
    email_on_complete: bool = False


class ExportJobResponse(BaseModel):
    id: UUID
    export_type: str
    status: str
    progress: float
    file_path: Optional[str]
    file_size: Optional[str]
    row_count: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    completed_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class FHIRExportRequest(BaseModel):
    resource_types: List[str] = Field(
        default=["Patient", "Observation"],
        description="FHIR resource types to include"
    )
    patient_id: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


# Synchronous exports (for smaller datasets)
@router.post("/excel")
def export_to_excel(
    request: ExportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Export data to Excel format (synchronous).
    
    For large datasets, use /exports/async/excel instead.
    """
    config = {
        "type": request.export_type,
        "patient_id": request.patient_id,
        "start_date": str(request.start_date) if request.start_date else None,
        "end_date": str(request.end_date) if request.end_date else None,
        "filters": request.filters or {},
        "user_id": str(current_user.id)
    }
    
    result = generate_excel_export(db, config)
    
    if not result["file_path"] or not os.path.exists(result["file_path"]):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate export file"
        )
    
    # Log export
    audit = get_audit_service(db)
    audit.log_export(current_user.id, request.export_type, result["row_count"], {
        "format": "excel",
        "file_size": result["file_size"]
    })
    
    filename = f"export_{request.export_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    
    return FileResponse(
        result["file_path"],
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=filename
    )


@router.post("/csv")
def export_to_csv(
    request: ExportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Export data to CSV format."""
    config = {
        "type": request.export_type,
        "patient_id": request.patient_id,
        "start_date": str(request.start_date) if request.start_date else None,
        "end_date": str(request.end_date) if request.end_date else None,
        "filters": request.filters or {},
        "user_id": str(current_user.id)
    }
    
    result = generate_csv_export(db, config)
    
    if not result["file_path"] or not os.path.exists(result["file_path"]):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate export file"
        )
    
    # Log export
    audit = get_audit_service(db)
    audit.log_export(current_user.id, request.export_type, result["row_count"], {
        "format": "csv",
        "file_size": result["file_size"]
    })
    
    filename = f"export_{request.export_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
    return FileResponse(
        result["file_path"],
        media_type="text/csv",
        filename=filename
    )


@router.post("/fhir")
def export_to_fhir(
    request: FHIRExportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Export data as FHIR R4 Bundle.
    
    Generates standards-compliant FHIR resources for EHR integration.
    """
    config = {
        "resource_types": request.resource_types,
        "patient_id": request.patient_id,
        "start_date": str(request.start_date) if request.start_date else None,
        "end_date": str(request.end_date) if request.end_date else None,
        "user_id": str(current_user.id)
    }
    
    result = generate_fhir_bundle(db, config)
    
    if not result["file_path"] or not os.path.exists(result["file_path"]):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate FHIR bundle"
        )
    
    # Log export
    audit = get_audit_service(db)
    audit.log_export(current_user.id, "fhir_bundle", result["resource_count"], {
        "format": "fhir_r4",
        "resource_types": request.resource_types
    })
    
    filename = f"fhir_bundle_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    
    return FileResponse(
        result["file_path"],
        media_type="application/fhir+json",
        filename=filename
    )


# Async exports (for large datasets)
@router.post("/async", response_model=ExportJobResponse)
def create_async_export(
    request: AsyncExportRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Create an asynchronous export job.
    
    Returns immediately with a job ID that can be polled for status.
    Use for large datasets that may take time to generate.
    """
    from app.tasks.export_tasks import (
        export_to_excel_async,
        export_to_csv_async,
        export_to_fhir_async
    )
    
    # Create export job record
    job = ExportJob(
        user_id=current_user.id,
        export_type=request.export_type,
        status="pending",
        parameters={
            "format": request.format,
            "patient_id": request.patient_id,
            "start_date": str(request.start_date) if request.start_date else None,
            "end_date": str(request.end_date) if request.end_date else None,
            "filters": request.filters,
            "email_on_complete": request.email_on_complete
        },
        expires_at=datetime.utcnow() + timedelta(hours=24)
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    
    # Queue async task
    config = {
        "type": request.export_type,
        "patient_id": request.patient_id,
        "start_date": str(request.start_date) if request.start_date else None,
        "end_date": str(request.end_date) if request.end_date else None,
        "filters": request.filters or {},
        "user_id": str(current_user.id)
    }
    
    if request.format == "excel":
        export_to_excel_async.delay(str(job.id), config)
    elif request.format == "csv":
        export_to_csv_async.delay(str(job.id), config)
    elif request.format == "fhir":
        export_to_fhir_async.delay(str(job.id), config)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported export format: {request.format}"
        )
    
    return job


@router.get("/jobs", response_model=List[ExportJobResponse])
def get_export_jobs(
    status_filter: Optional[str] = None,
    limit: int = Query(default=20, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get list of export jobs for the current user."""
    query = db.query(ExportJob).filter(ExportJob.user_id == current_user.id)
    
    if status_filter:
        query = query.filter(ExportJob.status == status_filter)
    
    jobs = query.order_by(ExportJob.created_at.desc()).limit(limit).all()
    
    return jobs


@router.get("/jobs/{job_id}", response_model=ExportJobResponse)
def get_export_job(
    job_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get status of a specific export job."""
    job = db.query(ExportJob).filter(
        ExportJob.id == job_id,
        ExportJob.user_id == current_user.id
    ).first()
    
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Export job not found"
        )
    
    return job


@router.get("/jobs/{job_id}/download")
def download_export(
    job_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Download completed export file."""
    job = db.query(ExportJob).filter(
        ExportJob.id == job_id,
        ExportJob.user_id == current_user.id
    ).first()
    
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Export job not found"
        )
    
    if job.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Export not ready. Current status: {job.status}"
        )
    
    if not job.file_path or not os.path.exists(job.file_path):
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Export file has expired or been deleted"
        )
    
    # Determine content type
    ext = os.path.splitext(job.file_path)[1].lower()
    content_types = {
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".csv": "text/csv",
        ".json": "application/fhir+json",
        ".pdf": "application/pdf"
    }
    content_type = content_types.get(ext, "application/octet-stream")
    
    filename = f"export_{job.export_type}_{job.created_at.strftime('%Y%m%d_%H%M%S')}{ext}"
    
    return FileResponse(
        job.file_path,
        media_type=content_type,
        filename=filename
    )


# FHIR-specific endpoints for EHR integration
@router.get("/fhir/Patient/{patient_id}")
def get_fhir_patient_resource(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get single patient as FHIR Patient resource."""
    resource = get_fhir_patient(db, patient_id)
    
    if not resource:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient not found: {patient_id}"
        )
    
    return resource


@router.get("/fhir/Patient/{patient_id}/Observation")
def get_fhir_observations_for_patient(
    patient_id: str,
    count: int = Query(default=100, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get measurements as FHIR Observation resources for a patient."""
    observations = get_fhir_observations(db, patient_id, count)
    
    return {
        "resourceType": "Bundle",
        "type": "searchset",
        "total": len(observations),
        "entry": [{"resource": obs} for obs in observations]
    }


# Quick exports (immediate download)
@router.get("/quick/measurements")
def quick_export_measurements(
    patient_id: Optional[str] = None,
    days: int = Query(default=7, ge=1, le=90),
    format: str = Query(default="csv", regex="^(csv|excel)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Quick export of recent measurements.
    
    Generates and downloads immediately for smaller date ranges.
    """
    config = {
        "type": "measurements",
        "patient_id": patient_id,
        "start_date": str(date.today() - timedelta(days=days)),
        "end_date": str(date.today()),
        "filters": {},
        "user_id": str(current_user.id)
    }
    
    if format == "csv":
        result = generate_csv_export(db, config)
        media_type = "text/csv"
        ext = "csv"
    else:
        result = generate_excel_export(db, config)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ext = "xlsx"
    
    if not result["file_path"]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate export"
        )
    
    filename = f"measurements_{days}days_{datetime.now().strftime('%Y%m%d')}.{ext}"
    
    return FileResponse(
        result["file_path"],
        media_type=media_type,
        filename=filename
    )


@router.get("/quick/alerts")
def quick_export_alerts(
    patient_id: Optional[str] = None,
    days: int = Query(default=7, ge=1, le=90),
    severity: Optional[str] = None,
    format: str = Query(default="csv", regex="^(csv|excel)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Quick export of recent alerts."""
    filters = {}
    if severity:
        filters["severity"] = severity
    
    config = {
        "type": "alerts",
        "patient_id": patient_id,
        "start_date": str(date.today() - timedelta(days=days)),
        "end_date": str(date.today()),
        "filters": filters,
        "user_id": str(current_user.id)
    }
    
    if format == "csv":
        result = generate_csv_export(db, config)
        media_type = "text/csv"
        ext = "csv"
    else:
        result = generate_excel_export(db, config)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ext = "xlsx"
    
    if not result["file_path"]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate export"
        )
    
    filename = f"alerts_{days}days_{datetime.now().strftime('%Y%m%d')}.{ext}"
    
    return FileResponse(
        result["file_path"],
        media_type=media_type,
        filename=filename
    )
