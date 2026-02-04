from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from typing import Optional
from datetime import datetime
from uuid import UUID

from app.database import get_db
from app.models.user import User
from app.models.alert import ClinicalAlert
from app.schemas.alert import (
    ClinicalAlertResponse, AlertAcknowledge, AlertListResponse, AlertStats
)
from app.utils.deps import get_current_user

router = APIRouter(prefix="/api/alerts", tags=["Clinical Alerts"])


@router.get("", response_model=AlertListResponse)
def list_alerts(
    patient_id: Optional[str] = None,
    severity: Optional[str] = None,
    alert_type: Optional[str] = None,
    acknowledged: Optional[bool] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List clinical alerts with filtering and pagination."""
    query = db.query(ClinicalAlert).filter(ClinicalAlert.user_id == current_user.id)
    
    if patient_id:
        query = query.filter(ClinicalAlert.patient_id == patient_id)
    if severity:
        query = query.filter(ClinicalAlert.severity == severity)
    if alert_type:
        query = query.filter(ClinicalAlert.alert_type == alert_type)
    if acknowledged is not None:
        query = query.filter(ClinicalAlert.acknowledged == acknowledged)
    
    total = query.count()
    pages = (total + page_size - 1) // page_size
    
    alerts = query.order_by(desc(ClinicalAlert.created_at)).offset(
        (page - 1) * page_size
    ).limit(page_size).all()
    
    return AlertListResponse(
        items=alerts,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages
    )


@router.get("/active", response_model=list[ClinicalAlertResponse])
def get_active_alerts(
    patient_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all unacknowledged alerts."""
    query = db.query(ClinicalAlert).filter(
        ClinicalAlert.user_id == current_user.id,
        ClinicalAlert.acknowledged == False
    )
    
    if patient_id:
        query = query.filter(ClinicalAlert.patient_id == patient_id)
    
    alerts = query.order_by(
        # Red alerts first, then amber, then green
        ClinicalAlert.severity.desc(),
        desc(ClinicalAlert.created_at)
    ).all()
    
    return alerts


@router.get("/stats", response_model=AlertStats)
def get_alert_stats(
    patient_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get alert statistics."""
    query = db.query(ClinicalAlert).filter(ClinicalAlert.user_id == current_user.id)
    
    if patient_id:
        query = query.filter(ClinicalAlert.patient_id == patient_id)
    
    total = query.count()
    unacknowledged = query.filter(ClinicalAlert.acknowledged == False).count()
    
    # Count by severity
    severity_counts = db.query(
        ClinicalAlert.severity,
        func.count(ClinicalAlert.id)
    ).filter(
        ClinicalAlert.user_id == current_user.id,
        ClinicalAlert.acknowledged == False
    )
    
    if patient_id:
        severity_counts = severity_counts.filter(ClinicalAlert.patient_id == patient_id)
    
    severity_counts = severity_counts.group_by(ClinicalAlert.severity).all()
    severity_dict = dict(severity_counts)
    
    # Count by type
    type_counts = db.query(
        ClinicalAlert.alert_type,
        func.count(ClinicalAlert.id)
    ).filter(
        ClinicalAlert.user_id == current_user.id,
        ClinicalAlert.acknowledged == False
    )
    
    if patient_id:
        type_counts = type_counts.filter(ClinicalAlert.patient_id == patient_id)
    
    type_counts = type_counts.group_by(ClinicalAlert.alert_type).all()
    
    return AlertStats(
        total_alerts=total,
        unacknowledged=unacknowledged,
        green_count=severity_dict.get("green", 0),
        amber_count=severity_dict.get("amber", 0),
        red_count=severity_dict.get("red", 0),
        by_type=dict(type_counts)
    )


@router.get("/{alert_id}", response_model=ClinicalAlertResponse)
def get_alert(
    alert_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get a single alert by ID."""
    alert = db.query(ClinicalAlert).filter(
        ClinicalAlert.id == alert_id,
        ClinicalAlert.user_id == current_user.id
    ).first()
    
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found"
        )
    
    return alert


@router.post("/{alert_id}/acknowledge", response_model=ClinicalAlertResponse)
def acknowledge_alert(
    alert_id: UUID,
    ack_data: AlertAcknowledge = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Acknowledge a clinical alert."""
    alert = db.query(ClinicalAlert).filter(
        ClinicalAlert.id == alert_id,
        ClinicalAlert.user_id == current_user.id
    ).first()
    
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found"
        )
    
    if alert.acknowledged:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Alert already acknowledged"
        )
    
    alert.acknowledged = True
    alert.acknowledged_by = current_user.id
    alert.acknowledged_at = datetime.utcnow()
    
    db.commit()
    db.refresh(alert)
    
    return alert


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert(
    alert_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a clinical alert."""
    alert = db.query(ClinicalAlert).filter(
        ClinicalAlert.id == alert_id,
        ClinicalAlert.user_id == current_user.id
    ).first()
    
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found"
        )
    
    db.delete(alert)
    db.commit()
