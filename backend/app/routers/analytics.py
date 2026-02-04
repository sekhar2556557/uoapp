from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import date, datetime, timedelta
from uuid import UUID
from pydantic import BaseModel, Field

from app.database import get_db
from app.models.user import User
from app.models.prediction import Prediction, ExportJob
from app.models.audit_log import AnalyticsDaily
from app.utils.deps import get_current_user
from app.services.analytics_engine import AnalyticsEngine
from app.services.audit_service import get_audit_service

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


# Request/Response Schemas
class DashboardResponse(BaseModel):
    kpis: dict
    trends: list
    alerts_summary: dict
    top_patients_at_risk: list
    measurement_distribution: dict
    hourly_activity: list
    period: dict


class KPIsResponse(BaseModel):
    total_measurements: int
    active_patients: int
    total_fluid_input_ml: float
    total_urine_output_ml: float
    net_balance_ml: float
    total_alerts: int
    critical_alerts: int
    unacknowledged_alerts: int
    compliance_score: float


class ComparisonRequest(BaseModel):
    period1_start: date
    period1_end: date
    period2_start: date
    period2_end: date


class PredictionResponse(BaseModel):
    patient_id: str
    model_type: str
    score: float
    risk_level: str
    factors: list
    recommendations: list
    created_at: datetime
    expires_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class StaffPerformanceResponse(BaseModel):
    user_id: str
    name: str
    role: str
    measurement_count: int
    patient_count: int


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    organization_id: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get comprehensive analytics dashboard data.
    
    Returns KPIs, trends, alerts summary, risk patients, and activity data.
    """
    engine = AnalyticsEngine(db)
    
    audit = get_audit_service(db)
    audit.log_view(current_user.id, "analytics_dashboard", None, {"organization_id": organization_id})
    
    return engine.get_dashboard_data(
        organization_id=organization_id,
        start_date=start_date,
        end_date=end_date
    )


@router.get("/kpis", response_model=KPIsResponse)
def get_kpis(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get key performance indicators for the specified period."""
    if not start_date:
        start_date = date.today() - timedelta(days=30)
    if not end_date:
        end_date = date.today()
    
    engine = AnalyticsEngine(db)
    start_dt = datetime.combine(start_date, datetime.min.time())
    end_dt = datetime.combine(end_date, datetime.max.time())
    
    return engine._calculate_kpis(start_dt, end_dt)


@router.get("/trends")
def get_trends(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get daily trends data for charts."""
    if not start_date:
        start_date = date.today() - timedelta(days=30)
    if not end_date:
        end_date = date.today()
    
    analytics = db.query(AnalyticsDaily).filter(
        AnalyticsDaily.date.between(start_date, end_date)
    ).order_by(AnalyticsDaily.date).all()
    
    return {
        "period": {"start": str(start_date), "end": str(end_date)},
        "data": [
            {
                "date": a.date.strftime("%Y-%m-%d"),
                "metrics": a.metrics
            }
            for a in analytics
        ]
    }


@router.post("/compare/periods")
def compare_periods(
    request: ComparisonRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Compare KPIs between two time periods.
    
    Returns KPIs for both periods and percentage changes.
    """
    engine = AnalyticsEngine(db)
    
    audit = get_audit_service(db)
    audit.log_view(current_user.id, "analytics_comparison", None, {
        "period1": f"{request.period1_start} to {request.period1_end}",
        "period2": f"{request.period2_start} to {request.period2_end}"
    })
    
    return engine.get_comparative_analysis("period", {
        "period1_start": str(request.period1_start),
        "period1_end": str(request.period1_end),
        "period2_start": str(request.period2_start),
        "period2_end": str(request.period2_end)
    })


@router.get("/predictions/{patient_id}", response_model=List[PredictionResponse])
def get_patient_predictions(
    patient_id: str,
    model_type: Optional[str] = None,
    include_expired: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get risk predictions for a specific patient."""
    query = db.query(Prediction).filter(Prediction.patient_id == patient_id)
    
    if model_type:
        query = query.filter(Prediction.model_type == model_type)
    
    if not include_expired:
        query = query.filter(Prediction.expires_at > datetime.utcnow())
    
    predictions = query.order_by(Prediction.created_at.desc()).all()
    
    return predictions


@router.get("/predictions")
def get_all_predictions(
    model_type: str = "aki_risk",
    risk_level: Optional[str] = None,
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get all current risk predictions.
    
    Useful for identifying high-risk patients across the organization.
    """
    query = db.query(Prediction).filter(
        Prediction.model_type == model_type,
        Prediction.expires_at > datetime.utcnow()
    )
    
    if risk_level:
        query = query.filter(Prediction.risk_level == risk_level)
    
    predictions = query.order_by(Prediction.score.desc()).limit(limit).all()
    
    return {
        "model_type": model_type,
        "count": len(predictions),
        "predictions": [
            {
                "patient_id": p.patient_id,
                "score": float(p.score),
                "risk_level": p.risk_level,
                "factors": p.factors[:3] if p.factors else [],
                "recommendations": p.recommendations[:2] if p.recommendations else [],
                "created_at": p.created_at.isoformat()
            }
            for p in predictions
        ]
    }


@router.get("/staff-performance", response_model=List[StaffPerformanceResponse])
def get_staff_performance(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get staff performance metrics.
    
    Shows measurement counts and patient coverage per staff member.
    """
    if current_user.role not in ["admin", "charge_nurse", "supervisor"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to view staff performance"
        )
    
    if not start_date:
        start_date = date.today() - timedelta(days=30)
    if not end_date:
        end_date = date.today()
    
    engine = AnalyticsEngine(db)
    return engine.get_staff_performance(start_date, end_date)


@router.get("/alerts-distribution")
def get_alerts_distribution(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get alerts breakdown by severity and type."""
    if not start_date:
        start_date = date.today() - timedelta(days=30)
    if not end_date:
        end_date = date.today()
    
    engine = AnalyticsEngine(db)
    start_dt = datetime.combine(start_date, datetime.min.time())
    end_dt = datetime.combine(end_date, datetime.max.time())
    
    return engine._get_alerts_summary(start_dt, end_dt)


@router.get("/measurement-distribution")
def get_measurement_distribution(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get measurement distribution by type and urine color."""
    if not start_date:
        start_date = date.today() - timedelta(days=30)
    if not end_date:
        end_date = date.today()
    
    engine = AnalyticsEngine(db)
    start_dt = datetime.combine(start_date, datetime.min.time())
    end_dt = datetime.combine(end_date, datetime.max.time())
    
    return engine._get_measurement_distribution(start_dt, end_dt)


@router.get("/patient/{patient_id}/summary")
def get_patient_analytics_summary(
    patient_id: str,
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get comprehensive analytics summary for a single patient.
    
    Includes measurements, alerts, fluid balance, and risk predictions.
    """
    from app.models import Measurement, ClinicalAlert, FluidBalance
    
    start_date = date.today() - timedelta(days=days)
    start_dt = datetime.combine(start_date, datetime.min.time())
    end_dt = datetime.now()
    
    # Measurements summary
    from sqlalchemy import func
    measurement_stats = db.query(
        func.count(Measurement.id),
        func.sum(Measurement.volume_ml),
        func.avg(Measurement.volume_ml)
    ).filter(
        Measurement.patient_id == patient_id,
        Measurement.measured_at.between(start_dt, end_dt)
    ).first()
    
    # Alerts summary
    alert_counts = db.query(
        ClinicalAlert.severity,
        func.count(ClinicalAlert.id)
    ).filter(
        ClinicalAlert.patient_id == patient_id,
        ClinicalAlert.created_at.between(start_dt, end_dt)
    ).group_by(ClinicalAlert.severity).all()
    
    # Latest fluid balance
    latest_balance = db.query(FluidBalance).filter(
        FluidBalance.patient_id == patient_id
    ).order_by(FluidBalance.date.desc()).first()
    
    # Current risk prediction
    risk_prediction = db.query(Prediction).filter(
        Prediction.patient_id == patient_id,
        Prediction.model_type == "aki_risk",
        Prediction.expires_at > datetime.utcnow()
    ).order_by(Prediction.created_at.desc()).first()
    
    return {
        "patient_id": patient_id,
        "period": {"days": days, "start": str(start_date), "end": str(date.today())},
        "measurements": {
            "total_count": measurement_stats[0] or 0,
            "total_volume_ml": float(measurement_stats[1] or 0),
            "avg_volume_ml": float(measurement_stats[2] or 0)
        },
        "alerts": {
            "by_severity": dict(alert_counts),
            "total": sum(c[1] for c in alert_counts)
        },
        "fluid_balance": {
            "date": str(latest_balance.date) if latest_balance else None,
            "total_input_ml": float(latest_balance.total_input_ml) if latest_balance else 0,
            "total_output_ml": float(latest_balance.total_output_ml) if latest_balance else 0,
            "balance_ml": float(latest_balance.balance_ml) if latest_balance else 0
        } if latest_balance else None,
        "risk_assessment": {
            "model_type": risk_prediction.model_type,
            "score": float(risk_prediction.score),
            "risk_level": risk_prediction.risk_level,
            "factors": risk_prediction.factors,
            "recommendations": risk_prediction.recommendations
        } if risk_prediction else None
    }


@router.get("/real-time/activity")
def get_realtime_activity(
    hours: int = Query(default=1, ge=1, le=24),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get real-time activity for the last N hours.
    
    Useful for monitoring dashboards and live updates.
    """
    from app.models import Measurement, ClinicalAlert
    from sqlalchemy import func
    
    start_dt = datetime.utcnow() - timedelta(hours=hours)
    
    recent_measurements = db.query(func.count(Measurement.id)).filter(
        Measurement.measured_at >= start_dt
    ).scalar()
    
    recent_alerts = db.query(func.count(ClinicalAlert.id)).filter(
        ClinicalAlert.created_at >= start_dt
    ).scalar()
    
    unack_alerts = db.query(func.count(ClinicalAlert.id)).filter(
        ClinicalAlert.created_at >= start_dt,
        ClinicalAlert.acknowledged == False
    ).scalar()
    
    # Last 5 measurements
    latest = db.query(Measurement).order_by(
        Measurement.measured_at.desc()
    ).limit(5).all()
    
    return {
        "period_hours": hours,
        "timestamp": datetime.utcnow().isoformat(),
        "summary": {
            "measurements": recent_measurements,
            "alerts": recent_alerts,
            "unacknowledged_alerts": unack_alerts
        },
        "latest_measurements": [
            {
                "id": str(m.id),
                "patient_id": m.patient_id,
                "type": m.measurement_type,
                "volume_ml": float(m.volume_ml),
                "measured_at": m.measured_at.isoformat()
            }
            for m in latest
        ]
    }
