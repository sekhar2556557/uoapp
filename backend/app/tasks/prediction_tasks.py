from datetime import datetime, timedelta
from decimal import Decimal
from celery import shared_task
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker

from app.config import settings

engine = create_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


@shared_task
def calculate_patient_prediction(patient_id: str, model_type: str = "aki_risk"):
    """Calculate risk prediction for a patient."""
    from app.models import Patient, Measurement, ClinicalAlert, Prediction, FluidBalance
    
    db = SessionLocal()
    try:
        patient = db.query(Patient).filter(Patient.patient_id == patient_id).first()
        
        # Get recent measurements (last 48 hours)
        cutoff = datetime.utcnow() - timedelta(hours=48)
        
        measurements = db.query(Measurement).filter(
            Measurement.patient_id == patient_id,
            Measurement.measured_at >= cutoff
        ).order_by(Measurement.measured_at.desc()).all()
        
        # Get recent alerts
        recent_alerts = db.query(ClinicalAlert).filter(
            ClinicalAlert.patient_id == patient_id,
            ClinicalAlert.created_at >= cutoff
        ).all()
        
        # Calculate AKI risk score
        if model_type == "aki_risk":
            score, risk_level, factors, recommendations = calculate_aki_risk(
                patient, measurements, recent_alerts, db
            )
        elif model_type == "deterioration":
            score, risk_level, factors, recommendations = calculate_deterioration_risk(
                patient, measurements, recent_alerts
            )
        else:
            return {"error": f"Unknown model type: {model_type}"}
        
        # Create or update prediction
        existing = db.query(Prediction).filter(
            Prediction.patient_id == patient_id,
            Prediction.model_type == model_type,
            Prediction.expires_at > datetime.utcnow()
        ).first()
        
        if existing:
            existing.score = score
            existing.risk_level = risk_level
            existing.factors = factors
            existing.recommendations = recommendations
            existing.created_at = datetime.utcnow()
            existing.expires_at = datetime.utcnow() + timedelta(hours=4)
        else:
            prediction = Prediction(
                patient_id=patient_id,
                model_type=model_type,
                score=score,
                risk_level=risk_level,
                factors=factors,
                recommendations=recommendations,
                expires_at=datetime.utcnow() + timedelta(hours=4)
            )
            db.add(prediction)
        
        db.commit()
        
        return {
            "patient_id": patient_id,
            "model_type": model_type,
            "score": float(score),
            "risk_level": risk_level
        }
        
    finally:
        db.close()


def calculate_aki_risk(patient, measurements, alerts, db):
    """Calculate AKI risk score based on clinical factors."""
    from app.models import FluidBalance
    
    score = 0.0
    factors = []
    recommendations = []
    
    # Factor 1: Urine output trend (0-0.3)
    urine_outputs = [m for m in measurements if m.measurement_type == "urine_output"]
    if urine_outputs:
        total_output = sum(float(m.volume_ml) for m in urine_outputs)
        hours = max((datetime.utcnow() - urine_outputs[-1].measured_at).total_seconds() / 3600, 1)
        output_per_hour = total_output / hours
        
        # Assume 70kg patient if weight not available
        weight = float(patient.weight_kg) if patient and patient.weight_kg else 70
        output_ml_kg_hr = output_per_hour / weight
        
        if output_ml_kg_hr < 0.3:
            score += 0.3
            factors.append({"factor": "Critical oliguria", "impact": "high", "value": f"{output_ml_kg_hr:.2f} ml/kg/hr"})
            recommendations.append("Urgent: Check serum creatinine, consider nephrology consult")
        elif output_ml_kg_hr < 0.5:
            score += 0.2
            factors.append({"factor": "Low urine output", "impact": "medium", "value": f"{output_ml_kg_hr:.2f} ml/kg/hr"})
            recommendations.append("Monitor urine output closely, ensure adequate hydration")
        elif output_ml_kg_hr < 1.0:
            score += 0.1
            factors.append({"factor": "Borderline urine output", "impact": "low", "value": f"{output_ml_kg_hr:.2f} ml/kg/hr"})
    
    # Factor 2: Urine color (0-0.2)
    dark_colors = [m for m in urine_outputs if m.color_code in ["amber", "orange", "brown"]]
    if dark_colors:
        dark_ratio = len(dark_colors) / max(len(urine_outputs), 1)
        if dark_ratio > 0.5:
            score += 0.2
            factors.append({"factor": "Dark urine color", "impact": "medium", "value": f"{dark_ratio*100:.0f}% dark"})
            recommendations.append("Assess hydration status, consider fluid challenge")
        elif dark_ratio > 0.2:
            score += 0.1
            factors.append({"factor": "Some dark urine", "impact": "low", "value": f"{dark_ratio*100:.0f}% dark"})
    
    # Factor 3: Negative fluid balance (0-0.2)
    today = datetime.utcnow().date()
    balance = db.query(FluidBalance).filter(
        FluidBalance.patient_id == patient.patient_id if patient else measurements[0].patient_id if measurements else None,
        FluidBalance.date == today
    ).first()
    
    if balance and float(balance.balance_ml) < -500:
        if float(balance.balance_ml) < -1000:
            score += 0.2
            factors.append({"factor": "Severe negative balance", "impact": "high", "value": f"{balance.balance_ml} ml"})
            recommendations.append("Urgent fluid replacement recommended")
        else:
            score += 0.1
            factors.append({"factor": "Negative fluid balance", "impact": "medium", "value": f"{balance.balance_ml} ml"})
            recommendations.append("Increase fluid intake")
    
    # Factor 4: Recent red alerts (0-0.15)
    red_alerts = [a for a in alerts if a.severity == "red"]
    if red_alerts:
        score += min(0.15, len(red_alerts) * 0.05)
        factors.append({"factor": "Recent critical alerts", "impact": "high", "value": f"{len(red_alerts)} alerts"})
    
    # Factor 5: Patient age (0-0.1)
    if patient and patient.age:
        if patient.age > 65:
            score += 0.1
            factors.append({"factor": "Advanced age", "impact": "low", "value": f"{patient.age} years"})
        elif patient.age > 55:
            score += 0.05
    
    # Determine risk level
    if score >= 0.7:
        risk_level = "critical"
        recommendations.insert(0, "CRITICAL: Immediate nephrology consultation recommended")
    elif score >= 0.5:
        risk_level = "high"
        recommendations.insert(0, "High risk: Close monitoring and proactive intervention needed")
    elif score >= 0.3:
        risk_level = "moderate"
        recommendations.insert(0, "Moderate risk: Enhanced monitoring recommended")
    else:
        risk_level = "low"
        recommendations = ["Continue routine monitoring"]
    
    return Decimal(str(round(score, 4))), risk_level, factors, recommendations


def calculate_deterioration_risk(patient, measurements, alerts):
    """Calculate general deterioration risk score."""
    score = 0.0
    factors = []
    recommendations = []
    
    # Similar logic but for general deterioration
    # Count concerning trends
    if len(measurements) >= 2:
        recent = measurements[:len(measurements)//2]
        older = measurements[len(measurements)//2:]
        
        # Check if output is declining
        recent_output = sum(float(m.volume_ml) for m in recent if m.measurement_type == "urine_output")
        older_output = sum(float(m.volume_ml) for m in older if m.measurement_type == "urine_output")
        
        if older_output > 0 and recent_output < older_output * 0.7:
            score += 0.25
            factors.append({"factor": "Declining urine output", "impact": "high", "value": "30%+ decrease"})
    
    # Alert frequency
    alert_count = len(alerts)
    if alert_count >= 5:
        score += 0.2
        factors.append({"factor": "Multiple alerts", "impact": "medium", "value": f"{alert_count} in 48h"})
    elif alert_count >= 2:
        score += 0.1
        factors.append({"factor": "Recent alerts", "impact": "low", "value": f"{alert_count} in 48h"})
    
    # Determine risk level
    if score >= 0.6:
        risk_level = "high"
        recommendations = ["Close monitoring required", "Consider escalation"]
    elif score >= 0.3:
        risk_level = "moderate"
        recommendations = ["Enhanced observation recommended"]
    else:
        risk_level = "low"
        recommendations = ["Continue routine care"]
    
    return Decimal(str(round(score, 4))), risk_level, factors, recommendations


@shared_task
def update_all_predictions():
    """Update predictions for all active patients."""
    from app.models import Measurement
    
    db = SessionLocal()
    try:
        # Get patients with recent measurements
        cutoff = datetime.utcnow() - timedelta(hours=48)
        active_patients = db.query(Measurement.patient_id).filter(
            Measurement.measured_at >= cutoff
        ).distinct().all()
        
        patient_ids = [p[0] for p in active_patients]
        
        for patient_id in patient_ids:
            calculate_patient_prediction.delay(patient_id, "aki_risk")
            calculate_patient_prediction.delay(patient_id, "deterioration")
        
        return {"updated_patients": len(patient_ids)}
        
    finally:
        db.close()
