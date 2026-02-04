from fastapi import APIRouter, Depends, HTTPException, Query, status, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime, timedelta
from uuid import UUID
from pydantic import BaseModel, Field, validator
from croniter import croniter
import os

from app.database import get_db
from app.models.user import User
from app.models.report_template import ReportTemplate, ScheduledReport, ReportRun
from app.utils.deps import get_current_user
from app.services.audit_service import get_audit_service
from app.services.report_generator import generate_report_file

router = APIRouter(prefix="/api/report-builder", tags=["Report Builder"])


# Pydantic Schemas
class ColumnConfig(BaseModel):
    field: str
    label: str
    type: str = "text"
    width: Optional[int] = None
    sortable: bool = True
    filterable: bool = True


class FilterConfig(BaseModel):
    field: str
    operator: str  # eq, neq, gt, gte, lt, lte, contains, in
    value: Optional[str] = None


class ChartConfig(BaseModel):
    type: str  # bar, line, pie, area
    x_field: str
    y_field: str
    title: Optional[str] = None
    color: Optional[str] = None


class TemplateConfig(BaseModel):
    columns: List[ColumnConfig] = []
    filters: List[FilterConfig] = []
    groupings: List[str] = []
    sorting: List[dict] = []
    charts: List[ChartConfig] = []
    aggregations: List[dict] = []


class ReportTemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    template_type: str = "custom"
    template_config: TemplateConfig
    is_public: bool = False


class ReportTemplateUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    template_config: Optional[TemplateConfig] = None
    is_public: Optional[bool] = None


class ReportTemplateResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    description: Optional[str]
    template_type: str
    template_config: dict
    is_public: bool
    is_system: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class ScheduledReportCreate(BaseModel):
    template_id: UUID
    name: str = Field(..., min_length=1, max_length=100)
    schedule_cron: str = Field(..., description="Cron expression (e.g., '0 9 * * 1' for Mondays at 9 AM)")
    timezone: str = "UTC"
    recipients: List[str] = []
    parameters: dict = {}
    export_format: str = "pdf"
    
    @validator("schedule_cron")
    def validate_cron(cls, v):
        try:
            croniter(v)
        except Exception:
            raise ValueError("Invalid cron expression")
        return v
    
    @validator("export_format")
    def validate_format(cls, v):
        if v not in ["pdf", "excel", "csv"]:
            raise ValueError("Export format must be pdf, excel, or csv")
        return v


class ScheduledReportUpdate(BaseModel):
    name: Optional[str] = None
    schedule_cron: Optional[str] = None
    timezone: Optional[str] = None
    recipients: Optional[List[str]] = None
    parameters: Optional[dict] = None
    export_format: Optional[str] = None
    is_active: Optional[bool] = None


class ScheduledReportResponse(BaseModel):
    id: UUID
    user_id: UUID
    template_id: UUID
    name: str
    schedule_cron: str
    timezone: str
    recipients: List[str]
    parameters: dict
    export_format: str
    last_run_at: Optional[datetime]
    next_run_at: Optional[datetime]
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


class ReportRunResponse(BaseModel):
    id: UUID
    scheduled_report_id: Optional[UUID]
    template_id: Optional[UUID]
    user_id: Optional[UUID]
    status: str
    file_path: Optional[str]
    file_format: Optional[str]
    file_size: Optional[str]
    row_count: Optional[str]
    error_message: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime
    
    class Config:
        from_attributes = True


class RunReportRequest(BaseModel):
    parameters: dict = {}
    export_format: str = "pdf"


# Template Management Endpoints
@router.post("/templates", response_model=ReportTemplateResponse)
def create_template(
    request: ReportTemplateCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new report template."""
    template = ReportTemplate(
        user_id=current_user.id,
        name=request.name,
        description=request.description,
        template_type=request.template_type,
        template_config=request.template_config.dict(),
        is_public=request.is_public,
        is_system=False
    )
    
    db.add(template)
    db.commit()
    db.refresh(template)
    
    audit = get_audit_service(db)
    audit.log_create(current_user.id, "report_template", str(template.id), {"name": template.name})
    
    return template


@router.get("/templates", response_model=List[ReportTemplateResponse])
def list_templates(
    template_type: Optional[str] = None,
    include_public: bool = True,
    include_system: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List available report templates."""
    query = db.query(ReportTemplate).filter(
        (ReportTemplate.user_id == current_user.id) |
        (ReportTemplate.is_public == True if include_public else False) |
        (ReportTemplate.is_system == True if include_system else False)
    )
    
    if template_type:
        query = query.filter(ReportTemplate.template_type == template_type)
    
    templates = query.order_by(ReportTemplate.updated_at.desc()).all()
    return templates


@router.get("/templates/{template_id}", response_model=ReportTemplateResponse)
def get_template(
    template_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get a specific report template."""
    template = db.query(ReportTemplate).filter(
        ReportTemplate.id == template_id,
        (ReportTemplate.user_id == current_user.id) |
        (ReportTemplate.is_public == True) |
        (ReportTemplate.is_system == True)
    ).first()
    
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found"
        )
    
    return template


@router.put("/templates/{template_id}", response_model=ReportTemplateResponse)
def update_template(
    template_id: UUID,
    request: ReportTemplateUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update a report template."""
    template = db.query(ReportTemplate).filter(
        ReportTemplate.id == template_id,
        ReportTemplate.user_id == current_user.id
    ).first()
    
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found or not owned by user"
        )
    
    if template.is_system:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System templates cannot be modified"
        )
    
    update_data = request.dict(exclude_unset=True)
    if "template_config" in update_data and update_data["template_config"]:
        update_data["template_config"] = update_data["template_config"].dict()
    
    for field, value in update_data.items():
        setattr(template, field, value)
    
    template.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(template)
    
    audit = get_audit_service(db)
    audit.log_update(current_user.id, "report_template", str(template.id), update_data)
    
    return template


@router.delete("/templates/{template_id}")
def delete_template(
    template_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a report template."""
    template = db.query(ReportTemplate).filter(
        ReportTemplate.id == template_id,
        ReportTemplate.user_id == current_user.id
    ).first()
    
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found or not owned by user"
        )
    
    if template.is_system:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System templates cannot be deleted"
        )
    
    audit = get_audit_service(db)
    audit.log_delete(current_user.id, "report_template", str(template.id), {"name": template.name})
    
    db.delete(template)
    db.commit()
    
    return {"message": "Template deleted successfully"}


# Run Report Endpoints
@router.post("/templates/{template_id}/run", response_model=ReportRunResponse)
def run_report(
    template_id: UUID,
    request: RunReportRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Run a report template immediately."""
    template = db.query(ReportTemplate).filter(
        ReportTemplate.id == template_id,
        (ReportTemplate.user_id == current_user.id) |
        (ReportTemplate.is_public == True) |
        (ReportTemplate.is_system == True)
    ).first()
    
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found"
        )
    
    # Create report run record
    run = ReportRun(
        template_id=template.id,
        user_id=current_user.id,
        status="pending",
        file_format=request.export_format,
        parameters=request.parameters
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    
    # Generate report in background
    from app.tasks.report_tasks import generate_report_async
    generate_report_async.delay(
        str(run.id),
        template.template_config,
        request.parameters,
        request.export_format
    )
    
    return run


@router.get("/runs", response_model=List[ReportRunResponse])
def list_report_runs(
    status_filter: Optional[str] = None,
    template_id: Optional[UUID] = None,
    limit: int = Query(default=20, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List report runs for the current user."""
    query = db.query(ReportRun).filter(ReportRun.user_id == current_user.id)
    
    if status_filter:
        query = query.filter(ReportRun.status == status_filter)
    
    if template_id:
        query = query.filter(ReportRun.template_id == template_id)
    
    runs = query.order_by(ReportRun.created_at.desc()).limit(limit).all()
    return runs


@router.get("/runs/{run_id}", response_model=ReportRunResponse)
def get_report_run(
    run_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get status of a specific report run."""
    run = db.query(ReportRun).filter(
        ReportRun.id == run_id,
        ReportRun.user_id == current_user.id
    ).first()
    
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report run not found"
        )
    
    return run


@router.get("/runs/{run_id}/download")
def download_report(
    run_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Download completed report file."""
    run = db.query(ReportRun).filter(
        ReportRun.id == run_id,
        ReportRun.user_id == current_user.id
    ).first()
    
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report run not found"
        )
    
    if run.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Report not ready. Current status: {run.status}"
        )
    
    if not run.file_path or not os.path.exists(run.file_path):
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Report file has expired or been deleted"
        )
    
    content_types = {
        "pdf": "application/pdf",
        "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv"
    }
    content_type = content_types.get(run.file_format, "application/octet-stream")
    
    ext_map = {"pdf": ".pdf", "excel": ".xlsx", "csv": ".csv"}
    ext = ext_map.get(run.file_format, "")
    filename = f"report_{run.created_at.strftime('%Y%m%d_%H%M%S')}{ext}"
    
    return FileResponse(
        run.file_path,
        media_type=content_type,
        filename=filename
    )


# Scheduled Reports Endpoints
@router.post("/scheduled", response_model=ScheduledReportResponse)
def create_scheduled_report(
    request: ScheduledReportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a scheduled report."""
    # Verify template exists and is accessible
    template = db.query(ReportTemplate).filter(
        ReportTemplate.id == request.template_id,
        (ReportTemplate.user_id == current_user.id) |
        (ReportTemplate.is_public == True) |
        (ReportTemplate.is_system == True)
    ).first()
    
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found"
        )
    
    # Calculate next run time
    cron = croniter(request.schedule_cron, datetime.utcnow())
    next_run = cron.get_next(datetime)
    
    scheduled = ScheduledReport(
        user_id=current_user.id,
        template_id=request.template_id,
        name=request.name,
        schedule_cron=request.schedule_cron,
        timezone=request.timezone,
        recipients=request.recipients,
        parameters=request.parameters,
        export_format=request.export_format,
        next_run_at=next_run,
        is_active=True
    )
    
    db.add(scheduled)
    db.commit()
    db.refresh(scheduled)
    
    audit = get_audit_service(db)
    audit.log_create(current_user.id, "scheduled_report", str(scheduled.id), {
        "name": scheduled.name,
        "schedule": scheduled.schedule_cron
    })
    
    return scheduled


@router.get("/scheduled", response_model=List[ScheduledReportResponse])
def list_scheduled_reports(
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List scheduled reports for the current user."""
    query = db.query(ScheduledReport).filter(ScheduledReport.user_id == current_user.id)
    
    if is_active is not None:
        query = query.filter(ScheduledReport.is_active == is_active)
    
    scheduled = query.order_by(ScheduledReport.next_run_at).all()
    return scheduled


@router.get("/scheduled/{scheduled_id}", response_model=ScheduledReportResponse)
def get_scheduled_report(
    scheduled_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get details of a scheduled report."""
    scheduled = db.query(ScheduledReport).filter(
        ScheduledReport.id == scheduled_id,
        ScheduledReport.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled report not found"
        )
    
    return scheduled


@router.put("/scheduled/{scheduled_id}", response_model=ScheduledReportResponse)
def update_scheduled_report(
    scheduled_id: UUID,
    request: ScheduledReportUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update a scheduled report."""
    scheduled = db.query(ScheduledReport).filter(
        ScheduledReport.id == scheduled_id,
        ScheduledReport.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled report not found"
        )
    
    update_data = request.dict(exclude_unset=True)
    
    # Recalculate next_run_at if schedule changes
    if "schedule_cron" in update_data:
        try:
            cron = croniter(update_data["schedule_cron"], datetime.utcnow())
            update_data["next_run_at"] = cron.get_next(datetime)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid cron expression"
            )
    
    for field, value in update_data.items():
        setattr(scheduled, field, value)
    
    scheduled.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(scheduled)
    
    audit = get_audit_service(db)
    audit.log_update(current_user.id, "scheduled_report", str(scheduled.id), update_data)
    
    return scheduled


@router.delete("/scheduled/{scheduled_id}")
def delete_scheduled_report(
    scheduled_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a scheduled report."""
    scheduled = db.query(ScheduledReport).filter(
        ScheduledReport.id == scheduled_id,
        ScheduledReport.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled report not found"
        )
    
    audit = get_audit_service(db)
    audit.log_delete(current_user.id, "scheduled_report", str(scheduled.id), {"name": scheduled.name})
    
    db.delete(scheduled)
    db.commit()
    
    return {"message": "Scheduled report deleted successfully"}


@router.post("/scheduled/{scheduled_id}/run")
def run_scheduled_report_now(
    scheduled_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Trigger a scheduled report to run immediately."""
    scheduled = db.query(ScheduledReport).filter(
        ScheduledReport.id == scheduled_id,
        ScheduledReport.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled report not found"
        )
    
    # Create run record
    run = ReportRun(
        scheduled_report_id=scheduled.id,
        template_id=scheduled.template_id,
        user_id=current_user.id,
        status="pending",
        file_format=scheduled.export_format,
        parameters=scheduled.parameters
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    
    # Queue generation task
    from app.tasks.report_tasks import generate_report_async
    template = db.query(ReportTemplate).filter(ReportTemplate.id == scheduled.template_id).first()
    
    if template:
        generate_report_async.delay(
            str(run.id),
            template.template_config,
            scheduled.parameters,
            scheduled.export_format
        )
    
    return {
        "message": "Report generation started",
        "run_id": str(run.id)
    }


@router.get("/scheduled/{scheduled_id}/runs", response_model=List[ReportRunResponse])
def get_scheduled_report_runs(
    scheduled_id: UUID,
    limit: int = Query(default=10, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get run history for a scheduled report."""
    scheduled = db.query(ScheduledReport).filter(
        ScheduledReport.id == scheduled_id,
        ScheduledReport.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled report not found"
        )
    
    runs = db.query(ReportRun).filter(
        ReportRun.scheduled_report_id == scheduled_id
    ).order_by(ReportRun.created_at.desc()).limit(limit).all()
    
    return runs


# Preset Templates
@router.get("/presets")
def get_preset_templates(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get available preset template configurations for common report types."""
    return {
        "presets": [
            {
                "name": "Daily Patient Summary",
                "type": "patient",
                "description": "Summary of measurements and alerts for a patient over 24 hours",
                "config": {
                    "columns": [
                        {"field": "measured_at", "label": "Time", "type": "datetime"},
                        {"field": "measurement_type", "label": "Type", "type": "text"},
                        {"field": "volume_ml", "label": "Volume (ml)", "type": "number"},
                        {"field": "color_code", "label": "Color", "type": "text"}
                    ],
                    "filters": [
                        {"field": "patient_id", "operator": "eq", "value": None}
                    ],
                    "groupings": [],
                    "sorting": [{"field": "measured_at", "direction": "desc"}],
                    "charts": [],
                    "aggregations": [
                        {"field": "volume_ml", "function": "sum", "label": "Total Volume"}
                    ]
                }
            },
            {
                "name": "Weekly Fluid Balance",
                "type": "patient",
                "description": "Fluid balance trends over 7 days",
                "config": {
                    "columns": [
                        {"field": "date", "label": "Date", "type": "date"},
                        {"field": "total_input_ml", "label": "Input (ml)", "type": "number"},
                        {"field": "total_output_ml", "label": "Output (ml)", "type": "number"},
                        {"field": "balance_ml", "label": "Balance (ml)", "type": "number"}
                    ],
                    "filters": [],
                    "groupings": [],
                    "sorting": [{"field": "date", "direction": "asc"}],
                    "charts": [
                        {"type": "line", "x_field": "date", "y_field": "balance_ml", "title": "Fluid Balance Trend"}
                    ],
                    "aggregations": []
                }
            },
            {
                "name": "Alert Summary",
                "type": "compliance",
                "description": "Summary of clinical alerts by severity and response time",
                "config": {
                    "columns": [
                        {"field": "severity", "label": "Severity", "type": "text"},
                        {"field": "alert_count", "label": "Count", "type": "number"},
                        {"field": "acknowledged", "label": "Acknowledged", "type": "number"},
                        {"field": "avg_response_time", "label": "Avg Response (min)", "type": "number"}
                    ],
                    "filters": [],
                    "groupings": ["severity"],
                    "sorting": [{"field": "severity", "direction": "asc"}],
                    "charts": [
                        {"type": "pie", "x_field": "severity", "y_field": "alert_count", "title": "Alerts by Severity"}
                    ],
                    "aggregations": []
                }
            },
            {
                "name": "Staff Activity Report",
                "type": "organization",
                "description": "Staff measurement activity and patient coverage",
                "config": {
                    "columns": [
                        {"field": "staff_name", "label": "Staff Member", "type": "text"},
                        {"field": "role", "label": "Role", "type": "text"},
                        {"field": "measurement_count", "label": "Measurements", "type": "number"},
                        {"field": "patient_count", "label": "Patients", "type": "number"}
                    ],
                    "filters": [],
                    "groupings": ["user_id"],
                    "sorting": [{"field": "measurement_count", "direction": "desc"}],
                    "charts": [
                        {"type": "bar", "x_field": "staff_name", "y_field": "measurement_count", "title": "Measurements by Staff"}
                    ],
                    "aggregations": []
                }
            }
        ]
    }
