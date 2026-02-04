from datetime import datetime, timedelta, date
from celery import shared_task
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker

from app.config import settings

engine = create_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


@shared_task
def aggregate_daily_analytics(target_date: str = None):
    """Aggregate daily analytics for all organizations."""
    from app.models import Measurement, ClinicalAlert, FluidBalance, AnalyticsDaily, Organization
    
    db = SessionLocal()
    try:
        if target_date:
            agg_date = datetime.strptime(target_date, "%Y-%m-%d").date()
        else:
            agg_date = (datetime.utcnow() - timedelta(days=1)).date()
        
        start_dt = datetime.combine(agg_date, datetime.min.time())
        end_dt = datetime.combine(agg_date, datetime.max.time())
        
        # Get all organizations (including None for unassigned)
        organizations = db.query(Organization).all()
        org_ids = [org.id for org in organizations] + [None]
        
        for org_id in org_ids:
            # Measurements metrics
            meas_query = db.query(Measurement).filter(
                Measurement.measured_at >= start_dt,
                Measurement.measured_at <= end_dt
            )
            
            alert_query = db.query(ClinicalAlert).filter(
                ClinicalAlert.created_at >= start_dt,
                ClinicalAlert.created_at <= end_dt
            )
            
            # Count measurements
            measurement_count = meas_query.count()
            
            # Sum volumes by type
            input_sum = db.query(func.sum(Measurement.volume_ml)).filter(
                Measurement.measured_at >= start_dt,
                Measurement.measured_at <= end_dt,
                Measurement.measurement_type == "fluid_input"
            ).scalar() or 0
            
            output_sum = db.query(func.sum(Measurement.volume_ml)).filter(
                Measurement.measured_at >= start_dt,
                Measurement.measured_at <= end_dt,
                Measurement.measurement_type == "urine_output"
            ).scalar() or 0
            
            # Unique patients
            unique_patients = db.query(func.count(func.distinct(Measurement.patient_id))).filter(
                Measurement.measured_at >= start_dt,
                Measurement.measured_at <= end_dt
            ).scalar() or 0
            
            # Alert counts by severity
            alert_green = alert_query.filter(ClinicalAlert.severity == "green").count()
            alert_amber = alert_query.filter(ClinicalAlert.severity == "amber").count()
            alert_red = alert_query.filter(ClinicalAlert.severity == "red").count()
            
            # AKI risk alerts
            aki_count = alert_query.filter(ClinicalAlert.alert_type == "aki_risk").count()
            
            # Average confidence score
            avg_confidence = db.query(func.avg(Measurement.confidence_score)).filter(
                Measurement.measured_at >= start_dt,
                Measurement.measured_at <= end_dt,
                Measurement.confidence_score.isnot(None)
            ).scalar() or 0
            
            # Measurements by type
            type_dist = db.query(
                Measurement.measurement_type,
                func.count(Measurement.id)
            ).filter(
                Measurement.measured_at >= start_dt,
                Measurement.measured_at <= end_dt
            ).group_by(Measurement.measurement_type).all()
            
            # Measurements by color
            color_dist = db.query(
                Measurement.color_code,
                func.count(Measurement.id)
            ).filter(
                Measurement.measured_at >= start_dt,
                Measurement.measured_at <= end_dt,
                Measurement.color_code.isnot(None)
            ).group_by(Measurement.color_code).all()
            
            # Alerts by type
            alert_type_dist = db.query(
                ClinicalAlert.alert_type,
                func.count(ClinicalAlert.id)
            ).filter(
                ClinicalAlert.created_at >= start_dt,
                ClinicalAlert.created_at <= end_dt
            ).group_by(ClinicalAlert.alert_type).all()
            
            metrics = {
                "patient_count": unique_patients,
                "measurement_count": measurement_count,
                "total_input_ml": float(input_sum),
                "total_output_ml": float(output_sum),
                "avg_balance_ml": float(input_sum - output_sum) / max(unique_patients, 1),
                "alert_count_green": alert_green,
                "alert_count_amber": alert_amber,
                "alert_count_red": alert_red,
                "aki_risk_count": aki_count,
                "avg_confidence_score": float(avg_confidence),
                "unique_patients": unique_patients,
                "measurements_by_type": dict(type_dist),
                "measurements_by_color": dict(color_dist),
                "alerts_by_type": dict(alert_type_dist)
            }
            
            # Upsert analytics record
            existing = db.query(AnalyticsDaily).filter(
                AnalyticsDaily.date == start_dt,
                AnalyticsDaily.organization_id == org_id
            ).first()
            
            if existing:
                existing.metrics = metrics
                existing.updated_at = datetime.utcnow()
            else:
                analytics = AnalyticsDaily(
                    date=start_dt,
                    organization_id=org_id,
                    metrics=metrics
                )
                db.add(analytics)
            
            db.commit()
        
        return {"date": str(agg_date), "organizations_processed": len(org_ids)}
        
    finally:
        db.close()


@shared_task
def calculate_kpis(organization_id: str = None, days: int = 30):
    """Calculate KPIs for dashboard."""
    from app.models import Measurement, ClinicalAlert, Patient
    
    db = SessionLocal()
    try:
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=days)
        
        # Total measurements
        total_measurements = db.query(func.count(Measurement.id)).filter(
            Measurement.measured_at >= start_date
        ).scalar()
        
        # Active patients (with measurements in period)
        active_patients = db.query(func.count(func.distinct(Measurement.patient_id))).filter(
            Measurement.measured_at >= start_date
        ).scalar()
        
        # Alert statistics
        total_alerts = db.query(func.count(ClinicalAlert.id)).filter(
            ClinicalAlert.created_at >= start_date
        ).scalar()
        
        red_alerts = db.query(func.count(ClinicalAlert.id)).filter(
            ClinicalAlert.created_at >= start_date,
            ClinicalAlert.severity == "red"
        ).scalar()
        
        unacknowledged = db.query(func.count(ClinicalAlert.id)).filter(
            ClinicalAlert.created_at >= start_date,
            ClinicalAlert.acknowledged == False
        ).scalar()
        
        # Average response time (time to acknowledge)
        ack_alerts = db.query(ClinicalAlert).filter(
            ClinicalAlert.created_at >= start_date,
            ClinicalAlert.acknowledged == True,
            ClinicalAlert.acknowledged_at.isnot(None)
        ).all()
        
        if ack_alerts:
            response_times = [(a.acknowledged_at - a.created_at).total_seconds() for a in ack_alerts]
            avg_response_minutes = sum(response_times) / len(response_times) / 60
        else:
            avg_response_minutes = 0
        
        # Compliance score (% of alerts acknowledged within 30 minutes)
        timely_acks = len([a for a in ack_alerts if (a.acknowledged_at - a.created_at).total_seconds() <= 1800])
        compliance_score = (timely_acks / max(len(ack_alerts), 1)) * 100
        
        return {
            "period_days": days,
            "total_measurements": total_measurements,
            "active_patients": active_patients,
            "total_alerts": total_alerts,
            "red_alerts": red_alerts,
            "unacknowledged_alerts": unacknowledged,
            "avg_response_minutes": round(avg_response_minutes, 1),
            "compliance_score": round(compliance_score, 1)
        }
        
    finally:
        db.close()
