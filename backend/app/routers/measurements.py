from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc
from typing import Optional
from datetime import datetime, date
from uuid import UUID
import os
import uuid as uuid_lib

from app.database import get_db
from app.models.user import User
from app.models.measurement import Measurement, FluidBalance
from app.schemas.measurement import (
    MeasurementCreate, MeasurementUpdate, MeasurementResponse,
    MeasurementListResponse, FluidBalanceResponse, ImageAnalysisResponse
)
from app.utils.deps import get_current_user
from app.services.image_analysis import analyze_urine_image
from app.services.clinical_alerts import check_and_create_alerts
from app.config import settings

router = APIRouter(prefix="/api/measurements", tags=["Measurements"])


@router.post("/analyze", response_model=ImageAnalysisResponse)
async def analyze_image(
    file: UploadFile = File(...),
    container_type: str = Query(default="measuring_cup"),
    marker_size_cm: float = Query(default=5.0),
    current_user: User = Depends(get_current_user)
):
    """Upload and analyze a urine image."""
    # Validate file type
    if not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be an image"
        )
    
    # Save file
    file_extension = file.filename.split(".")[-1] if file.filename else "jpg"
    file_name = f"{uuid_lib.uuid4()}.{file_extension}"
    file_path = os.path.join(settings.UPLOAD_DIR, file_name)
    
    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File too large"
        )
    
    with open(file_path, "wb") as f:
        f.write(content)
    
    # Analyze image
    try:
        result = analyze_urine_image(file_path, container_type, marker_size_cm)
        result["image_path"] = file_name
        return result
    except Exception as e:
        # Clean up file on error
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Image analysis failed: {str(e)}"
        )


@router.post("", response_model=MeasurementResponse, status_code=status.HTTP_201_CREATED)
def create_measurement(
    measurement_data: MeasurementCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new measurement."""
    measurement = Measurement(
        user_id=current_user.id,
        patient_id=measurement_data.patient_id,
        measurement_type=measurement_data.measurement_type,
        volume_ml=measurement_data.volume_ml,
        color_code=measurement_data.color_code,
        container_type=measurement_data.container_type,
        image_path=measurement_data.image_path,
        confidence_score=measurement_data.confidence_score,
        aruco_calibrated=measurement_data.aruco_calibrated,
        notes=measurement_data.notes,
        measured_at=measurement_data.measured_at or datetime.utcnow()
    )
    
    db.add(measurement)
    db.commit()
    db.refresh(measurement)
    
    # Update fluid balance
    update_fluid_balance(db, current_user.id, measurement_data.patient_id, measurement)
    
    # Check for clinical alerts
    check_and_create_alerts(db, current_user.id, measurement_data.patient_id)
    
    return measurement


@router.get("", response_model=MeasurementListResponse)
def list_measurements(
    patient_id: Optional[str] = None,
    measurement_type: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List measurements with filtering and pagination."""
    query = db.query(Measurement).filter(Measurement.user_id == current_user.id)
    
    if patient_id:
        query = query.filter(Measurement.patient_id == patient_id)
    if measurement_type:
        query = query.filter(Measurement.measurement_type == measurement_type)
    if start_date:
        query = query.filter(Measurement.measured_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        query = query.filter(Measurement.measured_at <= datetime.combine(end_date, datetime.max.time()))
    
    total = query.count()
    pages = (total + page_size - 1) // page_size
    
    measurements = query.order_by(desc(Measurement.measured_at)).offset(
        (page - 1) * page_size
    ).limit(page_size).all()
    
    return MeasurementListResponse(
        items=measurements,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages
    )


@router.get("/{measurement_id}", response_model=MeasurementResponse)
def get_measurement(
    measurement_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get a single measurement by ID."""
    measurement = db.query(Measurement).filter(
        Measurement.id == measurement_id,
        Measurement.user_id == current_user.id
    ).first()
    
    if not measurement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Measurement not found"
        )
    
    return measurement


@router.put("/{measurement_id}", response_model=MeasurementResponse)
def update_measurement(
    measurement_id: UUID,
    update_data: MeasurementUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update a measurement."""
    measurement = db.query(Measurement).filter(
        Measurement.id == measurement_id,
        Measurement.user_id == current_user.id
    ).first()
    
    if not measurement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Measurement not found"
        )
    
    for field, value in update_data.model_dump(exclude_unset=True).items():
        setattr(measurement, field, value)
    
    db.commit()
    db.refresh(measurement)
    
    return measurement


@router.delete("/{measurement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_measurement(
    measurement_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a measurement."""
    measurement = db.query(Measurement).filter(
        Measurement.id == measurement_id,
        Measurement.user_id == current_user.id
    ).first()
    
    if not measurement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Measurement not found"
        )
    
    # Delete associated image if exists
    if measurement.image_path:
        image_full_path = os.path.join(settings.UPLOAD_DIR, measurement.image_path)
        if os.path.exists(image_full_path):
            os.remove(image_full_path)
    
    db.delete(measurement)
    db.commit()


def update_fluid_balance(db: Session, user_id: UUID, patient_id: str, measurement: Measurement):
    """Update or create fluid balance record for the day."""
    measurement_date = measurement.measured_at.date()
    
    balance = db.query(FluidBalance).filter(
        FluidBalance.user_id == user_id,
        FluidBalance.patient_id == patient_id,
        FluidBalance.date == measurement_date
    ).first()
    
    if not balance:
        balance = FluidBalance(
            user_id=user_id,
            patient_id=patient_id,
            date=measurement_date
        )
        db.add(balance)
    
    # Recalculate totals for the day
    day_measurements = db.query(Measurement).filter(
        Measurement.user_id == user_id,
        Measurement.patient_id == patient_id,
        Measurement.measured_at >= datetime.combine(measurement_date, datetime.min.time()),
        Measurement.measured_at <= datetime.combine(measurement_date, datetime.max.time())
    ).all()
    
    total_input = sum(m.volume_ml for m in day_measurements if m.measurement_type == "fluid_input")
    total_output = sum(m.volume_ml for m in day_measurements if m.measurement_type == "urine_output")
    
    balance.total_input_ml = total_input
    balance.total_output_ml = total_output
    balance.balance_ml = total_input - total_output
    
    db.commit()
