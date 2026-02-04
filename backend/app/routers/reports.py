from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional
from datetime import date, datetime, timedelta
from uuid import UUID
import io

from app.database import get_db
from app.models.user import User
from app.models.measurement import Measurement, FluidBalance
from app.models.alert import ClinicalAlert
from app.schemas.measurement import FluidBalanceResponse
from app.utils.deps import get_current_user
from app.services.pdf_generator import generate_clinical_report

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("/fluid-balance", response_model=list[FluidBalanceResponse])
def get_fluid_balance(
    patient_id: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get fluid balance records for a patient."""
    if not start_date:
        start_date = date.today() - timedelta(days=7)
    if not end_date:
        end_date = date.today()
    
    balances = db.query(FluidBalance).filter(
        FluidBalance.user_id == current_user.id,
        FluidBalance.patient_id == patient_id,
        FluidBalance.date >= start_date,
        FluidBalance.date <= end_date
    ).order_by(FluidBalance.date).all()
    
    return balances


@router.get("/charts/fluid-trend")
def get_fluid_trend_chart(
    patient_id: str,
    days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get fluid balance trend data for charts."""
    start_date = date.today() - timedelta(days=days)
    
    balances = db.query(FluidBalance).filter(
        FluidBalance.user_id == current_user.id,
        FluidBalance.patient_id == patient_id,
        FluidBalance.date >= start_date
    ).order_by(FluidBalance.date).all()
    
    return {
        "labels": [b.date.isoformat() for b in balances],
        "datasets": [
            {
                "label": "Input (ml)",
                "data": [float(b.total_input_ml) for b in balances],
                "borderColor": "#1890ff",
                "backgroundColor": "rgba(24, 144, 255, 0.1)"
            },
            {
                "label": "Output (ml)",
                "data": [float(b.total_output_ml) for b in balances],
                "borderColor": "#52c41a",
                "backgroundColor": "rgba(82, 196, 26, 0.1)"
            },
            {
                "label": "Balance (ml)",
                "data": [float(b.balance_ml) for b in balances],
                "borderColor": "#722ed1",
                "backgroundColor": "rgba(114, 46, 209, 0.1)"
            }
        ]
    }


@router.get("/charts/measurement-distribution")
def get_measurement_distribution(
    patient_id: str,
    days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get measurement type distribution for charts."""
    start_date = datetime.now() - timedelta(days=days)
    
    distribution = db.query(
        Measurement.measurement_type,
        func.count(Measurement.id),
        func.sum(Measurement.volume_ml)
    ).filter(
        Measurement.user_id == current_user.id,
        Measurement.patient_id == patient_id,
        Measurement.measured_at >= start_date
    ).group_by(Measurement.measurement_type).all()
    
    return {
        "types": [d[0] for d in distribution],
        "counts": [d[1] for d in distribution],
        "volumes": [float(d[2]) if d[2] else 0 for d in distribution]
    }


@router.get("/charts/color-distribution")
def get_color_distribution(
    patient_id: str,
    days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get urine color distribution for charts."""
    start_date = datetime.now() - timedelta(days=days)
    
    distribution = db.query(
        Measurement.color_code,
        func.count(Measurement.id)
    ).filter(
        Measurement.user_id == current_user.id,
        Measurement.patient_id == patient_id,
        Measurement.measurement_type == "urine_output",
        Measurement.color_code.isnot(None),
        Measurement.measured_at >= start_date
    ).group_by(Measurement.color_code).all()
    
    color_map = {
        "pale_straw": "#f0f5e6",
        "transparent_yellow": "#f5f5c6",
        "dark_yellow": "#e6c35c",
        "amber": "#d4a84b",
        "orange": "#cc7a00",
        "brown": "#8b4513"
    }
    
    return {
        "labels": [d[0].replace("_", " ").title() for d in distribution],
        "data": [d[1] for d in distribution],
        "colors": [color_map.get(d[0], "#cccccc") for d in distribution]
    }


@router.post("/pdf")
def generate_pdf_report(
    patient_id: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Generate a PDF clinical report."""
    if not start_date:
        start_date = date.today() - timedelta(days=7)
    if not end_date:
        end_date = date.today()
    
    # Get data for report
    measurements = db.query(Measurement).filter(
        Measurement.user_id == current_user.id,
        Measurement.patient_id == patient_id,
        Measurement.measured_at >= datetime.combine(start_date, datetime.min.time()),
        Measurement.measured_at <= datetime.combine(end_date, datetime.max.time())
    ).order_by(Measurement.measured_at).all()
    
    fluid_balances = db.query(FluidBalance).filter(
        FluidBalance.user_id == current_user.id,
        FluidBalance.patient_id == patient_id,
        FluidBalance.date >= start_date,
        FluidBalance.date <= end_date
    ).order_by(FluidBalance.date).all()
    
    alerts = db.query(ClinicalAlert).filter(
        ClinicalAlert.user_id == current_user.id,
        ClinicalAlert.patient_id == patient_id,
        ClinicalAlert.created_at >= datetime.combine(start_date, datetime.min.time()),
        ClinicalAlert.created_at <= datetime.combine(end_date, datetime.max.time())
    ).order_by(ClinicalAlert.created_at).all()
    
    # Generate PDF
    pdf_buffer = generate_clinical_report(
        patient_id=patient_id,
        start_date=start_date,
        end_date=end_date,
        measurements=measurements,
        fluid_balances=fluid_balances,
        alerts=alerts,
        user=current_user
    )
    
    return StreamingResponse(
        io.BytesIO(pdf_buffer),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=clinical_report_{patient_id}_{start_date}_{end_date}.pdf"
        }
    )
