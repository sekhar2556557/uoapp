from datetime import datetime, timedelta, date
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
import redis
import json

from app.config import settings
from app.models import Measurement, ClinicalAlert, FluidBalance, AnalyticsDaily, Patient, Prediction

# Redis client for caching
redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)


class AnalyticsEngine:
    def __init__(self, db: Session):
        self.db = db
    
    def get_dashboard_data(
        self,
        organization_id: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> Dict[str, Any]:
        """Get comprehensive dashboard data."""
        if not start_date:
            start_date = date.today() - timedelta(days=30)
        if not end_date:
            end_date = date.today()
        
        cache_key = f"dashboard:{organization_id}:{start_date}:{end_date}"
        cached = redis_client.get(cache_key)
        if cached:
            return json.loads(cached)
        
        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.max.time())
        
        data = {
            "kpis": self._calculate_kpis(start_dt, end_dt),
            "trends": self._get_trends(start_dt, end_dt),
            "alerts_summary": self._get_alerts_summary(start_dt, end_dt),
            "top_patients_at_risk": self._get_top_risk_patients(),
            "measurement_distribution": self._get_measurement_distribution(start_dt, end_dt),
            "hourly_activity": self._get_hourly_activity(start_dt, end_dt),
            "period": {"start": str(start_date), "end": str(end_date)}
        }
        
        redis_client.setex(cache_key, settings.ANALYTICS_CACHE_TTL, json.dumps(data, default=str))
        
        return data
    
    def _calculate_kpis(self, start_dt: datetime, end_dt: datetime) -> Dict[str, Any]:
        """Calculate key performance indicators."""
        # Total measurements
        total_meas = self.db.query(func.count(Measurement.id)).filter(
            Measurement.measured_at.between(start_dt, end_dt)
        ).scalar()
        
        # Active patients
        active_patients = self.db.query(func.count(func.distinct(Measurement.patient_id))).filter(
            Measurement.measured_at.between(start_dt, end_dt)
        ).scalar()
        
        # Total volume
        total_input = self.db.query(func.sum(Measurement.volume_ml)).filter(
            Measurement.measured_at.between(start_dt, end_dt),
            Measurement.measurement_type == "fluid_input"
        ).scalar() or 0
        
        total_output = self.db.query(func.sum(Measurement.volume_ml)).filter(
            Measurement.measured_at.between(start_dt, end_dt),
            Measurement.measurement_type == "urine_output"
        ).scalar() or 0
        
        # Alerts
        total_alerts = self.db.query(func.count(ClinicalAlert.id)).filter(
            ClinicalAlert.created_at.between(start_dt, end_dt)
        ).scalar()
        
        red_alerts = self.db.query(func.count(ClinicalAlert.id)).filter(
            ClinicalAlert.created_at.between(start_dt, end_dt),
            ClinicalAlert.severity == "red"
        ).scalar()
        
        unack_alerts = self.db.query(func.count(ClinicalAlert.id)).filter(
            ClinicalAlert.created_at.between(start_dt, end_dt),
            ClinicalAlert.acknowledged == False
        ).scalar()
        
        # Compliance (alerts acknowledged within 30 min)
        ack_alerts = self.db.query(ClinicalAlert).filter(
            ClinicalAlert.created_at.between(start_dt, end_dt),
            ClinicalAlert.acknowledged == True
        ).all()
        
        timely = sum(1 for a in ack_alerts if a.acknowledged_at and 
                     (a.acknowledged_at - a.created_at).total_seconds() <= 1800)
        compliance = (timely / max(len(ack_alerts), 1)) * 100
        
        return {
            "total_measurements": total_meas,
            "active_patients": active_patients,
            "total_fluid_input_ml": float(total_input),
            "total_urine_output_ml": float(total_output),
            "net_balance_ml": float(total_input - total_output),
            "total_alerts": total_alerts,
            "critical_alerts": red_alerts,
            "unacknowledged_alerts": unack_alerts,
            "compliance_score": round(compliance, 1)
        }
    
    def _get_trends(self, start_dt: datetime, end_dt: datetime) -> List[Dict]:
        """Get daily trends data."""
        analytics = self.db.query(AnalyticsDaily).filter(
            AnalyticsDaily.date.between(start_dt, end_dt)
        ).order_by(AnalyticsDaily.date).all()
        
        return [
            {
                "date": a.date.strftime("%Y-%m-%d"),
                "metrics": a.metrics
            }
            for a in analytics
        ]
    
    def _get_alerts_summary(self, start_dt: datetime, end_dt: datetime) -> Dict:
        """Get alerts breakdown."""
        severity_counts = self.db.query(
            ClinicalAlert.severity,
            func.count(ClinicalAlert.id)
        ).filter(
            ClinicalAlert.created_at.between(start_dt, end_dt)
        ).group_by(ClinicalAlert.severity).all()
        
        type_counts = self.db.query(
            ClinicalAlert.alert_type,
            func.count(ClinicalAlert.id)
        ).filter(
            ClinicalAlert.created_at.between(start_dt, end_dt)
        ).group_by(ClinicalAlert.alert_type).all()
        
        return {
            "by_severity": dict(severity_counts),
            "by_type": dict(type_counts)
        }
    
    def _get_top_risk_patients(self, limit: int = 10) -> List[Dict]:
        """Get patients with highest risk scores."""
        predictions = self.db.query(Prediction).filter(
            Prediction.model_type == "aki_risk",
            Prediction.risk_level.in_(["high", "critical"]),
            Prediction.expires_at > datetime.utcnow()
        ).order_by(desc(Prediction.score)).limit(limit).all()
        
        return [
            {
                "patient_id": p.patient_id,
                "risk_score": float(p.score),
                "risk_level": p.risk_level,
                "factors": p.factors[:3] if p.factors else []
            }
            for p in predictions
        ]
    
    def _get_measurement_distribution(self, start_dt: datetime, end_dt: datetime) -> Dict:
        """Get measurement type and color distribution."""
        type_dist = self.db.query(
            Measurement.measurement_type,
            func.count(Measurement.id),
            func.sum(Measurement.volume_ml)
        ).filter(
            Measurement.measured_at.between(start_dt, end_dt)
        ).group_by(Measurement.measurement_type).all()
        
        color_dist = self.db.query(
            Measurement.color_code,
            func.count(Measurement.id)
        ).filter(
            Measurement.measured_at.between(start_dt, end_dt),
            Measurement.color_code.isnot(None)
        ).group_by(Measurement.color_code).all()
        
        return {
            "by_type": [
                {"type": t[0], "count": t[1], "volume": float(t[2] or 0)}
                for t in type_dist
            ],
            "by_color": [
                {"color": c[0], "count": c[1]}
                for c in color_dist
            ]
        }
    
    def _get_hourly_activity(self, start_dt: datetime, end_dt: datetime) -> List[Dict]:
        """Get hourly measurement activity heatmap data."""
        # This would need database-specific hour extraction
        # Simplified version - group by date and approximate
        daily = self.db.query(
            func.date(Measurement.measured_at),
            func.count(Measurement.id)
        ).filter(
            Measurement.measured_at.between(start_dt, end_dt)
        ).group_by(func.date(Measurement.measured_at)).all()
        
        return [{"date": str(d[0]), "count": d[1]} for d in daily]
    
    def get_comparative_analysis(
        self,
        compare_type: str,  # period, cohort, staff
        params: Dict
    ) -> Dict:
        """Get comparative analysis data."""
        if compare_type == "period":
            return self._compare_periods(params)
        elif compare_type == "cohort":
            return self._compare_cohorts(params)
        else:
            return {"error": f"Unknown comparison type: {compare_type}"}
    
    def _compare_periods(self, params: Dict) -> Dict:
        """Compare two time periods."""
        period1_start = datetime.strptime(params["period1_start"], "%Y-%m-%d")
        period1_end = datetime.strptime(params["period1_end"], "%Y-%m-%d")
        period2_start = datetime.strptime(params["period2_start"], "%Y-%m-%d")
        period2_end = datetime.strptime(params["period2_end"], "%Y-%m-%d")
        
        kpis1 = self._calculate_kpis(period1_start, period1_end)
        kpis2 = self._calculate_kpis(period2_start, period2_end)
        
        # Calculate changes
        changes = {}
        for key in kpis1:
            if isinstance(kpis1[key], (int, float)):
                val1 = kpis1[key]
                val2 = kpis2[key]
                if val1 > 0:
                    changes[key] = round(((val2 - val1) / val1) * 100, 1)
                else:
                    changes[key] = 0
        
        return {
            "period1": {"dates": f"{period1_start.date()} to {period1_end.date()}", "kpis": kpis1},
            "period2": {"dates": f"{period2_start.date()} to {period2_end.date()}", "kpis": kpis2},
            "changes_percent": changes
        }
    
    def _compare_cohorts(self, params: Dict) -> Dict:
        """Compare patient cohorts."""
        # Placeholder for cohort comparison logic
        return {"message": "Cohort comparison requires patient grouping criteria"}
    
    def get_staff_performance(self, start_date: date, end_date: date) -> List[Dict]:
        """Get staff performance metrics."""
        from app.models import User
        
        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.max.time())
        
        staff_stats = self.db.query(
            Measurement.user_id,
            func.count(Measurement.id).label("measurement_count"),
            func.count(func.distinct(Measurement.patient_id)).label("patient_count")
        ).filter(
            Measurement.measured_at.between(start_dt, end_dt)
        ).group_by(Measurement.user_id).all()
        
        result = []
        for stat in staff_stats:
            user = self.db.query(User).filter(User.id == stat.user_id).first()
            if user:
                result.append({
                    "user_id": str(stat.user_id),
                    "name": user.full_name or user.email,
                    "role": user.role,
                    "measurement_count": stat.measurement_count,
                    "patient_count": stat.patient_count
                })
        
        return sorted(result, key=lambda x: x["measurement_count"], reverse=True)
