from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta, date
from uuid import UUID
from decimal import Decimal

from app.models.measurement import Measurement, FluidBalance
from app.models.alert import ClinicalAlert
from app.config import settings


def check_and_create_alerts(
    db: Session,
    user_id: UUID,
    patient_id: str
) -> list[ClinicalAlert]:
    """
    Check patient data and create clinical alerts if thresholds are exceeded.
    
    Args:
        db: Database session
        user_id: ID of the user/clinician
        patient_id: ID of the patient
    
    Returns:
        List of created alerts
    """
    created_alerts = []
    
    # Check fluid balance
    balance_alert = check_fluid_balance_alert(db, user_id, patient_id)
    if balance_alert:
        created_alerts.append(balance_alert)
    
    # Check urine output trend
    output_alert = check_urine_output_alert(db, user_id, patient_id)
    if output_alert:
        created_alerts.append(output_alert)
    
    # Check for concerning urine color
    color_alert = check_urine_color_alert(db, user_id, patient_id)
    if color_alert:
        created_alerts.append(color_alert)
    
    return created_alerts


def check_fluid_balance_alert(
    db: Session,
    user_id: UUID,
    patient_id: str
) -> ClinicalAlert | None:
    """Check for negative fluid balance and create alert if needed."""
    today = date.today()
    
    balance = db.query(FluidBalance).filter(
        FluidBalance.user_id == user_id,
        FluidBalance.patient_id == patient_id,
        FluidBalance.date == today
    ).first()
    
    if not balance:
        return None
    
    balance_ml = float(balance.balance_ml)
    
    # Check if alert already exists for today
    existing = db.query(ClinicalAlert).filter(
        ClinicalAlert.user_id == user_id,
        ClinicalAlert.patient_id == patient_id,
        ClinicalAlert.alert_type == "negative_balance",
        ClinicalAlert.created_at >= datetime.combine(today, datetime.min.time()),
        ClinicalAlert.acknowledged == False
    ).first()
    
    if existing:
        return None
    
    if balance_ml <= settings.FLUID_BALANCE_RED_THRESHOLD:
        alert = ClinicalAlert(
            user_id=user_id,
            patient_id=patient_id,
            alert_type="negative_balance",
            severity="red",
            message=f"Critical negative fluid balance: {balance_ml:.0f} ml",
            recommendation="Urgent review required. Consider IV fluid replacement. "
                          "Assess for signs of hypovolemia and end-organ perfusion."
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return alert
    
    elif balance_ml <= settings.FLUID_BALANCE_AMBER_THRESHOLD:
        alert = ClinicalAlert(
            user_id=user_id,
            patient_id=patient_id,
            alert_type="negative_balance",
            severity="amber",
            message=f"Negative fluid balance: {balance_ml:.0f} ml",
            recommendation="Monitor closely. Increase oral fluid intake if tolerated. "
                          "Consider IV fluids if intake remains poor."
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return alert
    
    return None


def check_urine_output_alert(
    db: Session,
    user_id: UUID,
    patient_id: str
) -> ClinicalAlert | None:
    """Check for low urine output and create AKI risk alert."""
    # Get measurements from last 6 hours
    six_hours_ago = datetime.utcnow() - timedelta(hours=6)
    
    measurements = db.query(Measurement).filter(
        Measurement.user_id == user_id,
        Measurement.patient_id == patient_id,
        Measurement.measurement_type == "urine_output",
        Measurement.measured_at >= six_hours_ago
    ).all()
    
    if len(measurements) < 2:
        return None
    
    # Calculate total output
    total_output = sum(float(m.volume_ml) for m in measurements)
    
    # Estimate output per hour
    time_span_hours = (datetime.utcnow() - measurements[0].measured_at).total_seconds() / 3600
    if time_span_hours < 1:
        time_span_hours = 1
    
    output_per_hour = total_output / time_span_hours
    
    # Assume average patient weight of 70kg for ml/kg/hr calculation
    # In real system, this should come from patient data
    estimated_weight = 70
    output_ml_kg_hr = output_per_hour / estimated_weight
    
    # Check if alert already exists
    existing = db.query(ClinicalAlert).filter(
        ClinicalAlert.user_id == user_id,
        ClinicalAlert.patient_id == patient_id,
        ClinicalAlert.alert_type == "low_output",
        ClinicalAlert.created_at >= six_hours_ago,
        ClinicalAlert.acknowledged == False
    ).first()
    
    if existing:
        return None
    
    if output_ml_kg_hr <= settings.URINE_OUTPUT_RED_THRESHOLD:
        alert = ClinicalAlert(
            user_id=user_id,
            patient_id=patient_id,
            alert_type="aki_risk",
            severity="red",
            message=f"Critical oliguria: {output_ml_kg_hr:.2f} ml/kg/hr (AKI Stage 1+ criteria)",
            recommendation="URGENT: Potential AKI. Check serum creatinine immediately. "
                          "Review medications for nephrotoxins. Ensure adequate perfusion. "
                          "Consider nephrology consultation."
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return alert
    
    elif output_ml_kg_hr <= settings.URINE_OUTPUT_AMBER_THRESHOLD:
        alert = ClinicalAlert(
            user_id=user_id,
            patient_id=patient_id,
            alert_type="low_output",
            severity="amber",
            message=f"Low urine output: {output_ml_kg_hr:.2f} ml/kg/hr",
            recommendation="Monitor urine output closely. Ensure adequate hydration. "
                          "Review medications. Consider checking renal function."
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return alert
    
    return None


def check_urine_color_alert(
    db: Session,
    user_id: UUID,
    patient_id: str
) -> ClinicalAlert | None:
    """Check for concerning urine color and create alert."""
    # Get most recent measurement
    latest = db.query(Measurement).filter(
        Measurement.user_id == user_id,
        Measurement.patient_id == patient_id,
        Measurement.measurement_type == "urine_output",
        Measurement.color_code.isnot(None)
    ).order_by(Measurement.measured_at.desc()).first()
    
    if not latest:
        return None
    
    color_code = latest.color_code
    
    # Check if alert already exists for same color in last 4 hours
    four_hours_ago = datetime.utcnow() - timedelta(hours=4)
    existing = db.query(ClinicalAlert).filter(
        ClinicalAlert.user_id == user_id,
        ClinicalAlert.patient_id == patient_id,
        ClinicalAlert.alert_type == "urine_color",
        ClinicalAlert.created_at >= four_hours_ago,
        ClinicalAlert.acknowledged == False
    ).first()
    
    if existing:
        return None
    
    if color_code == "brown":
        alert = ClinicalAlert(
            user_id=user_id,
            patient_id=patient_id,
            alert_type="urine_color",
            severity="red",
            message="Brown urine detected - requires immediate evaluation",
            recommendation="URGENT: Brown urine may indicate severe dehydration, "
                          "rhabdomyolysis, liver disease, or hematuria. "
                          "Order UA, CMP, LFTs, CK. Consider nephrology consultation."
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return alert
    
    elif color_code == "orange":
        alert = ClinicalAlert(
            user_id=user_id,
            patient_id=patient_id,
            alert_type="urine_color",
            severity="amber",
            message="Orange urine detected - may indicate dehydration or liver issues",
            recommendation="Check hydration status and liver function. "
                          "Review medications (some may cause orange urine). "
                          "Increase fluid intake and monitor."
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return alert
    
    return None
